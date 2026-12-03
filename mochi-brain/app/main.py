"""Local Brain API and same-origin virtual device simulator."""

import asyncio
from contextlib import asynccontextmanager
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings, load_settings
from app.events import BackpressureError, EventBus
from app.gateway.device_auth import DeviceCredentials
from app.gateway.frames import CompanionTickEvent
from app.gateway.library import router as library_router
from app.gateway.session import DeviceHub
from app.gateway.websocket import TicketStore, router
from app.observability import configure_logging
from app.owner.api import OwnerManager
from app.owner.api import router as owner_router
from app.resources import frontend_root
from app.storage.companion import CompanionStore
from app.storage.library import LibraryStore


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configure_logging(settings.log_level)
        from app.providers.http import configured_endpoints

        configured_endpoints(settings.provider)  # Validate explicit services before opening stores.
        app.state.body_credentials = DeviceCredentials.from_env(settings.body.enabled)
        app.state.owner_credentials = DeviceCredentials.from_env(
            settings.owner.enabled, variable="MOCHI_OWNER_KEYS"
        )
        if app.state.body_credentials.overlaps(app.state.owner_credentials):
            raise ValueError("Owner credentials must differ from every device credential")
        bus = EventBus(settings.event_queue_size, settings.event_timeout_s)
        app.state.bus = bus
        app.state.hub = DeviceHub(
            settings,
            CompanionStore(settings.data_dir / "companion.sqlite3"),
            LibraryStore(settings.data_dir / "library.sqlite3"),
        )
        app.state.owner = OwnerManager(app.state.hub)
        app.state.hub.owner_manager = app.state.owner
        app.state.tickets = TicketStore()
        bus.subscribe("*", app.state.hub.handle)
        await bus.start()

        async def companion_clock():
            previous = monotonic()
            while True:
                await asyncio.sleep(1)
                now = monotonic()
                seconds, previous = min(86400, max(0.001, now - previous)), now
                for session in list(app.state.hub.sessions.values()):
                    try:
                        await bus.publish(
                            CompanionTickEvent(
                                device_id=session.device_id,
                                session_id=session.session_id,
                                turn_id=uuid4(),
                                payload={"seconds": seconds},
                            )
                        )
                    except BackpressureError:
                        pass  # Skip this clock tick; never retry a partially queued event.

        clock_task = asyncio.create_task(companion_clock(), name="companion-clock")
        try:
            yield
        finally:
            clock_task.cancel()
            await asyncio.gather(clock_task, return_exceptions=True)
            await app.state.owner.close()
            await bus.close()
            await app.state.hub.close()

    app = FastAPI(title="Mochi Brain", version="0.8.0", lifespan=lifespan)
    app.include_router(router)
    app.include_router(library_router)
    app.include_router(owner_router)

    @app.get("/health")
    async def health():
        return {
            "status": "ok" if app.state.bus.started else "stopped",
            "phase": 7,
            "provider_mode": settings.provider.mode,
            "simulated": settings.provider.mode == "mock",
            "protocol_version": "0.1-draft",
        }

    dist = frontend_root()

    @app.get("/", include_in_schema=False)
    async def simulator():
        if not (dist / "index.html").is_file():
            return JSONResponse(
                {"detail": "Build simulator first: see simulator/README.md"}, status_code=503
            )
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    # The directory may be built after the app factory is imported.
    app.mount("/assets", StaticFiles(directory=dist / "assets", check_dir=False), name="assets")

    return app
