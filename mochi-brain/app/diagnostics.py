"""Offline readiness checks; configuration is never presented as a successful API call."""

import importlib.metadata
import platform
import sqlite3

from app.providers.http import configured_endpoints
from app.resources import frontend_root, source_root


def diagnose(settings):
    checks = []
    services = {
        name: {"mode": "mock", "configured": False, "live_verified": False}
        for name in ("asr", "llm", "tts", "embedding", "rerank", "search")
    }
    try:
        endpoints = configured_endpoints(settings.provider)
        for name, endpoint in endpoints.items():
            services[name] = {
                "mode": "http",
                "configured": True,
                "live_verified": False,
                "model": endpoint.model,
            }
        checks.append({"name": "provider_configuration", "passed": True})
    except ValueError:
        checks.append(
            {
                "name": "provider_configuration",
                "passed": False,
                "detail": "Selected service configuration is incomplete or invalid",
            }
        )
    frontend = frontend_root()
    checks.append(
        {
            "name": "frontend_build",
            "passed": (frontend / "index.html").is_file() and (frontend / "assets").is_dir(),
        }
    )
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE VIRTUAL TABLE readiness_probe USING fts5(text)")
        checks.append({"name": "sqlite_fts5", "passed": True})
    except sqlite3.DatabaseError:
        checks.append({"name": "sqlite_fts5", "passed": False})
    finally:
        db.close()
    from app.gateway.device_auth import DeviceCredentials

    try:
        body = DeviceCredentials.from_env(settings.body.enabled)
        owner = DeviceCredentials.from_env(settings.owner.enabled, variable="MOCHI_OWNER_KEYS")
        if body.overlaps(owner):
            raise ValueError
        checks.append({"name": "enabled_device_credentials", "passed": True})
    except ValueError:
        checks.append(
            {
                "name": "enabled_device_credentials",
                "passed": False,
                "detail": "Enabled device/owner credentials are missing, invalid or reused",
            }
        )
    return {
        "passed": all(check["passed"] for check in checks),
        "offline": True,
        "version": importlib.metadata.version("mochi-brain"),
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "provider_mode": settings.provider.mode,
        "services": services,
        "checks": checks,
        "source_checkout": source_root() is not None,
        "voice_input_available": settings.provider.mode == "mock" or services["asr"]["configured"],
        "voice_output_available": settings.provider.mode == "mock" or services["tts"]["configured"],
        "api_calls_made": 0,
        "hardware_verified": False,
    }
