"""Standalone Brain acceptance: service selection, tools, proposals, diagnostics and assets."""

import json
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError
from test_websocket import connected

from app.agent.harness import AgentHarness, AgentInput
from app.config import ProviderSettings, Settings
from app.diagnostics import diagnose
from app.library.runtime import LibraryRuntime
from app.main import create_app
from app.providers.base import TextChunk, ToolCall
from app.providers.http import configured_endpoints
from app.providers.registry import create_mock_providers, create_providers
from app.resources import frontend_root
from app.scheduler.parsing import parse_reminder
from app.storage.library import LibraryStore


@pytest.fixture
def endpoint_env(monkeypatch):
    for service in ("LLM", "ASR", "TTS", "EMBEDDING", "RERANK", "SEARCH"):
        for name, value in [
            ("URL", "https://fixture.invalid/" + service.lower()),
            ("MODEL", "fixture"),
            ("API_KEY", "secret-fixture"),
        ]:
            monkeypatch.setenv(f"MOCHI_{service}_{name}", value)
    monkeypatch.setenv("MOCHI_TTS_VOICE", "fixture-voice")


@pytest.mark.parametrize(
    "services", [("asr",), ("tts",), ("embedding", "rerank"), ("search",), ("asr", "tts", "search")]
)
def test_services_enable_independently_without_implicit_activation(endpoint_env, services):
    settings = ProviderSettings(mode="llm", additional_http_services=services)
    providers = create_providers(settings)
    assert {name for name, mode in providers.service_modes.items() if mode == "http"} == {
        "llm",
        *services,
    }
    assert providers.voice_available("input") == ("asr" in services)
    assert providers.voice_available("output") == ("tts" in services)


@pytest.mark.parametrize(
    "settings",
    [
        {"mode": "mock", "additional_http_services": ["asr"]},
        {"mode": "llm", "additional_http_services": ["tts", "tts"]},
        {"mode": "llm", "additional_http_services": ["unknown"]},
    ],
)
def test_service_selection_is_validated(settings):
    with pytest.raises(ValidationError):
        ProviderSettings(**settings)


@pytest.mark.parametrize("service", ["asr", "tts", "embedding", "rerank", "search"])
def test_selected_service_cannot_silently_fall_back_to_mock(endpoint_env, monkeypatch, service):
    monkeypatch.delenv(f"MOCHI_{service.upper()}_MODEL")
    with pytest.raises(ValueError):
        configured_endpoints(ProviderSettings(mode="llm", additional_http_services=(service,)))


@pytest.mark.parametrize(
    "text,delta,title",
    [
        ("10分钟后提醒我喝水", timedelta(minutes=10), "喝水"),
        ("提醒我2小时后看看远处", timedelta(hours=2), "看看远处"),
        ("请1天后提醒我复习。", timedelta(days=1), "复习"),
        ("明天09:30提醒我读书", timedelta(days=1, hours=-0.5), "读书"),
        ("今天11点提醒我休息", timedelta(hours=1), "休息"),
    ],
)
def test_reminder_time_is_explicit_and_not_guessed(text, delta, title):
    now = datetime(2026, 11, 30, 10, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
    result = parse_reminder(text, now)
    assert result["title"] == title and datetime.fromisoformat(result["due_at"]) == now + delta


@pytest.mark.parametrize(
    "text",
    [
        "明天提醒我学习",
        "不要提醒我",
        "0分钟后提醒我喝水",
        "367天后提醒我复习",
        "明天25:00提醒我睡觉",
        "明天9:提醒我喝水",
        "今天09:00提醒我喝水",
    ],
)
def test_ambiguous_invalid_or_past_reminder_does_not_create_proposal(text):
    now = datetime(2026, 11, 30, 10, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
    assert parse_reminder(text, now) is None


async def test_chat_reminder_is_only_pending_until_explicit_confirmation(tmp_path):
    app = create_app(Settings(data_dir=tmp_path))
    async with app.router.lifespan_context(app):
        async with connected(app) as socket:
            await socket.send(
                socket.event("text_input", {"text": "10分钟后提醒我喝水"}, str(uuid4()))
            )
            plan = await socket.until("behavior_plan")
            assert "待确认" in plan["payload"]["text"] and plan["payload"]["source"] == "local"
            session = next(iter(app.state.hub.sessions.values()))
            reminder = session.library.reminders.list()[0]
            assert reminder["status"] == "pending" and not session.library.reminders.due()
            assert session.providers.policy.total_calls == 0
            await socket.send(
                socket.event("library_request", {"op": "reminder_confirm", "id": reminder["id"]})
            )
            await socket.until("library_result")
            assert session.library.reminders.list()[0]["status"] == "active"


async def test_model_only_sees_allowed_tools_and_behavior_still_passes_validation():
    providers = create_mock_providers(ProviderSettings())

    class Model:
        async def stream(self, request):
            names = {tool.name for tool in request.tools}
            assert "set_reminder" not in names and "pet_behavior" in names
            yield TextChunk(
                simulated=True,
                final=True,
                tool_calls=[ToolCall(id="1", name="pet_behavior", arguments={"name": "wag_tail"})],
            )

    providers.llm = Model()
    chunks = [chunk async for chunk in AgentHarness(providers).stream(AgentInput(text="打个招呼"))]
    assert next(chunk.action for chunk in chunks if chunk.action).name == "wag_tail"


async def test_readonly_mcp_cannot_create_reminder_proposals():
    with_store = LibraryStore()
    try:
        runtime = LibraryRuntime(
            with_store, "fixture", create_mock_providers(ProviderSettings()), Settings().library
        )
        await runtime.mcp.dispatch(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26"},
            }
        )
        response = await runtime.mcp.dispatch(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "set_reminder",
                    "arguments": {
                        "op": "reminder_add",
                        "title": "test",
                        "due_at": "2027-01-01T10:00:00+08:00",
                    },
                },
            }
        )
        assert "error" in response and not runtime.reminders.list()
    finally:
        with_store.close()


def test_diagnostics_are_offline_and_exclude_credentials(endpoint_env):
    report = diagnose(Settings(provider=ProviderSettings(mode="llm")))
    assert report["passed"] and report["api_calls_made"] == 0
    assert (
        report["services"]["llm"]["configured"] and not report["services"]["llm"]["live_verified"]
    )
    assert not report["voice_input_available"] and not report["voice_output_available"]
    assert "secret-fixture" not in json.dumps(report)
    assert (frontend_root() / "index.html").is_file()


def test_public_bundle_allowlist_excludes_private_files():
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "scripts/build_release.py"
    spec = importlib.util.spec_from_file_location("build_release", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    files = [str(p.relative_to(module.ROOT)) for p in module.public_files()]
    assert "app/main.py" in files and "simulator/dist/index.html" in files
    assert ".env.example" in files and ".env.llm.local" not in files
    assert ".env.body.local" not in files and not any(name.startswith("certs/") for name in files)
    assert not any(
        "/data/" in name or name.endswith(".sqlite3") or "__pycache__" in name for name in files
    )


def test_body_lan_provisioning_permissions_sans_and_key_idempotency(tmp_path):
    import importlib.util

    from app.gateway.device_auth import DeviceCredentials
    from app.local_env import load_private_env
    from app.transport import client_context, server_options

    path = Path(__file__).resolve().parents[1] / "scripts/setup_body_lan.py"
    spec = importlib.util.spec_from_file_location("setup_body_lan", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    info1 = module.provision(tmp_path, lan_ip="10.21.33.8", hostname="mochi-mac", port=8443)
    assert info1["wss_url"] == "wss://10.21.33.8:8443/ws/body"
    assert "IP:10.21.33.8" in info1["san"] and "DNS:mochi-mac.local" in info1["san"]

    for secret_file in (
        tmp_path / ".env.body.local",
        tmp_path / "certs/body-lan/device-client.env",
        tmp_path / "certs/body-lan/ca.key",
        tmp_path / "certs/body-lan/server.key",
    ):
        assert (secret_file.stat().st_mode & 0o077) == 0

    brain_env, device_env = {}, {}
    load_private_env(tmp_path / ".env.body.local", brain_env)
    load_private_env(tmp_path / "certs/body-lan/device-client.env", device_env)
    creds = DeviceCredentials.from_env(True, brain_env)
    key1 = device_env["MOCHI_BODY_DEVICE_KEY"]
    assert creds.accepts("body:mochi-001", f"Bearer {key1}")
    assert key1 not in json.dumps(info1)

    server_options(
        "10.21.33.8",
        8443,
        cert=tmp_path / "certs/body-lan/server.pem",
        key=tmp_path / "certs/body-lan/server.key",
    )
    assert client_context(tmp_path / "certs/body-lan/ca.pem") is not None

    # Re-provisioning without rotate_key preserves existing device key.
    module.provision(tmp_path, lan_ip="10.21.33.9", hostname="mochi-mac", port=8443)
    device_env2 = {}
    load_private_env(tmp_path / "certs/body-lan/device-client.env", device_env2)
    assert device_env2["MOCHI_BODY_DEVICE_KEY"] == key1

    # Rotating explicitly issues a new key.
    module.provision(
        tmp_path, lan_ip="10.21.33.9", hostname="mochi-mac", port=8443, rotate_key=True
    )
    device_env3 = {}
    load_private_env(tmp_path / "certs/body-lan/device-client.env", device_env3)
    assert device_env3["MOCHI_BODY_DEVICE_KEY"] != key1
