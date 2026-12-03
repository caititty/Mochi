"""Loopback owner operations share the existing scoped library and privacy policies."""

import asyncio
from contextlib import asynccontextmanager
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Request
from pydantic import TypeAdapter, ValidationError

from app.gateway.websocket import local_origin_allowed, loopback_peer
from app.library.models import LibraryRequest
from app.library.runtime import LibraryRuntime
from app.observability import trace_scope
from app.providers.registry import create_providers
from app.rag.documents import MAX_BYTES, filename
from app.rag.engine import validate_category

OPERATION_TIMEOUT_S = 20

router = APIRouter()
request_adapter = TypeAdapter(LibraryRequest)
INVALIDATES = frozenset(
    {
        "memory_delete",
        "memory_edit",
        "memory_decide",
        "history_delete",
        "document_delete",
        "document_import",
        "document_permission",
    }
)


class OwnerManager:
    def __init__(self, hub):
        self.hub = hub
        self.busy = set()
        self.tasks = set()
        self.closing = False

    @asynccontextmanager
    async def operation(self, identity):
        if self.closing:
            raise HTTPException(503, "Owner service is stopping")
        if identity in self.busy:
            raise HTTPException(409, "A management operation for this device is running")
        self.busy.add(identity)
        task = asyncio.current_task()
        self.tasks.add(task)
        try:
            async with asyncio.timeout(OPERATION_TIMEOUT_S):
                with trace_scope():
                    yield
        except TimeoutError:
            raise HTTPException(408, "Owner operation timed out") from None
        except (ValueError, PermissionError):
            raise HTTPException(
                409, "Record unavailable, changed or operation not permitted"
            ) from None
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "Owner operation failed") from None
        finally:
            self.busy.discard(identity)
            self.tasks.discard(task)

    async def execute(self, identity, data=None, *, upload=None):
        op = data.op if data is not None else "document_import"
        if op in INVALIDATES:
            for session in list(self.hub.sessions.values()):
                if session.device_id != identity:
                    continue
                if session.library_task and not session.library_task.done():
                    session.library_task.cancel()
                    await asyncio.gather(session.library_task, return_exceptions=True)
                if session.active_turn or session.pending_actions:
                    await self.hub.cancel(session, "user")
                session.agent.history.clear()
                session.status()
        runtime = LibraryRuntime(
            self.hub.library_store,
            identity,
            create_providers(self.hub.settings.provider),
            self.hub.settings.library,
        )
        if upload is not None:
            result = await runtime.knowledge.ingest(**upload)
        else:
            result = await runtime.request(data)
        return {"device_id": identity, "op": op, "data": result}

    async def close(self):
        self.closing = True
        tasks = list(self.tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def authorize(request, identity):
    if not request.app.state.hub.settings.owner.enabled:
        raise HTTPException(404, "Owner service is disabled")
    if (
        not loopback_peer(request.client)
        or not local_origin_allowed(request.headers)
        or request.url.query
    ):
        raise HTTPException(403, "Local same-origin management only")
    if not request.app.state.owner_credentials.accepts(
        identity, request.headers.get("authorization", "")
    ):
        raise HTTPException(401, "Owner credentials required for this device")


async def limited_body(request, maximum):
    content = bytearray()
    async for part in request.stream():
        content.extend(part)
        if len(content) > maximum:
            raise HTTPException(413, "Request exceeds size limit")
    if not content:
        raise HTTPException(422, "Request body is empty")
    return bytes(content)


@router.post("/api/owner/{device_id}/library")
async def library_request(request: Request, device_id: str):
    authorize(request, device_id)
    manager = request.app.state.owner
    async with manager.operation(device_id):
        raw = await limited_body(request, 65536)
        try:
            data = request_adapter.validate_json(raw)
        except ValidationError:
            raise HTTPException(422, "Invalid library request") from None
        return await manager.execute(device_id, data)


@router.post("/api/owner/{device_id}/import")
async def document_import(request: Request, device_id: str):
    authorize(request, device_id)
    manager = request.app.state.owner
    async with manager.operation(device_id):
        try:
            name = filename(unquote(request.headers.get("x-document-name", "")))
            expected = request.headers.get("x-document-version")
            if expected and (not expected.isdecimal() or not 0 < int(expected) < 1000000):
                raise ValueError
            allow = request.headers.get("x-allow-external", "false")
            if allow not in {"true", "false"}:
                raise ValueError
            category = validate_category(request.headers.get("x-document-category", "general"))
        except ValueError:
            raise HTTPException(422, "Invalid document metadata") from None
        raw = await limited_body(request, MAX_BYTES)
        return await manager.execute(
            device_id,
            upload={
                "name": name,
                "raw": raw,
                "allow_external": allow == "true",
                "expected_version": int(expected) if expected else None,
                "category": category,
            },
        )
