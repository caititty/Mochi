"""Native contract tests use synthetic credentials, telemetry and ASGI transports only."""

import asyncio
import json
import time
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import httpx
import jsonschema
import pytest
from pydantic import ValidationError
from test_websocket import Socket, connected, get_ticket

from app.config import BodySettings, ProviderSettings, Settings, load_settings
from app.gateway.adapters import BodyAdapter
from app.gateway.body_models import BodyHello, BodyStatus
from app.gateway.device_auth import DeviceCredentials
from app.gateway.device_policy import DeviceProfile, adjust_action, motion_block_reason
from app.gateway.messages import Action
from app.main import create_app
from app.providers.base import AudioChunk
from app.speech.output import AudioOutput
from app.speech.pcm import unpack_pcm

ROOT = Path(__file__).resolve().parents[1]
KEY = "test-fixture-key-not-a-secret-12345678"
IDENTITY = "body:fixture-001"


def hello():
    return json.loads((ROOT / "evaluation/fixtures/body-hello.json").read_text())


def status(ready=False):
    value = json.loads((ROOT / "protocol/body-reference/status.example.json").read_text())
    if ready:
        value["battery"].update(
            soc_percent=80, charging_state="not_charging", temperature_C=28, sample_age_ms=0
        )
        value.update(core_temperature_C=30, core_sample_age_ms=0, active_transport="wifi")
    return value


class NativeSocket(Socket):
    async def open(self, *, key=KEY, origin=None, peer="127.0.0.1", scheme="ws", query=b""):
        headers = [
            (b"host", b"127.0.0.1:8000"),
            (b"device-id", IDENTITY.encode()),
            (b"authorization", f"Bearer {key}".encode()),
            (b"client-id", str(uuid4()).encode()),
        ]
        if origin is not None:
            headers.append((b"origin", origin.encode()))
        scope = {
            "type": "websocket",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1",
            "scheme": scheme,
            "path": "/ws/body",
            "raw_path": b"/ws/body",
            "query_string": query,
            "root_path": "",
            "headers": headers,
            "client": (peer, 12345),
            "server": ("127.0.0.1", 8000),
            "subprotocols": [],
        }
        self.task = asyncio.create_task(self.app(scope, self.incoming.get, self.outgoing.put))
        await self.incoming.put({"type": "websocket.connect"})
        return await asyncio.wait_for(self.outgoing.get(), 1)


@pytest.fixture
async def native_app(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCHI_BODY_KEYS", json.dumps({IDENTITY: KEY}))
    app = create_app(
        Settings(
            data_dir=tmp_path,
            provider=ProviderSettings(mock_delay_s=0.01),
            body=BodySettings(enabled=True, allow_motion_requests=True, cancel_timeout_s=0.2),
        )
    )
    async with app.router.lifespan_context(app):
        yield app


@asynccontextmanager
async def native(app, value=None):
    socket = NativeSocket(app)
    assert (await socket.open())["type"] == "websocket.accept"
    await socket.send(value or hello())
    response = await socket.until("hello")
    socket.ticket = response
    assert "library_token" not in response and not response["hardware_verified"]
    await socket.until("device_snapshot")
    try:
        yield socket
    finally:
        await socket.close()


@pytest.mark.parametrize(
    "keys",
    [
        None,
        {},
        {"virtual": KEY},
        {IDENTITY: "short"},
        {IDENTITY: KEY, "body:other": KEY},
        {IDENTITY: KEY + "\n"},
    ],
)
def test_invalid_credentials_fail_without_echoing_material(keys):
    raw = json.dumps(keys)
    with pytest.raises(ValueError) as error:
        DeviceCredentials.from_env(True, {"MOCHI_BODY_KEYS": raw})
    assert KEY not in str(error.value)
    assert not DeviceCredentials.from_env(False, {"MOCHI_BODY_KEYS": raw}).accepts(
        IDENTITY, "Bearer " + KEY
    )


def test_credential_identity_binding_and_explicit_environment():
    auth = DeviceCredentials.from_env(True, {"MOCHI_BODY_KEYS": json.dumps({IDENTITY: KEY})})
    assert auth.accepts(IDENTITY, "Bearer " + KEY)
    assert not auth.accepts("body:other", "Bearer " + KEY)
    assert not auth.accepts(IDENTITY, "Bearer " + KEY + "x")
    assert not auth.accepts(IDENTITY, "Basic " + KEY)
    settings = load_settings(
        environ={"MOCHI_BODY_ENABLED": "true", "MOCHI_BODY_ALLOW_MOTION": "false"}
    )
    assert settings.body.enabled and not settings.body.allow_motion_requests


@pytest.mark.parametrize(
    "change",
    [
        {"actions": ["nod"]},
        {"actions": ["rest"]},
        {"cancel_ack": False},
        {"audio_envelope": "opus"},
        {"max_pcm_bytes": 641},
        {"expressions": ["smile"]},
        {"actions": ["wag_tail", "wag_tail"]},
        {"max_action_ms": 2001},
    ],
)
def test_invalid_or_unapproved_body_capabilities(change):
    value = hello()
    value["capabilities"].update(change)
    with pytest.raises(ValidationError):
        BodyHello.model_validate_json(json.dumps(value))


def test_snapshot_and_examples_validate_without_body_repository():
    for name in ("status", "command"):
        jsonschema.validate(
            json.loads((ROOT / f"protocol/body-reference/{name}.example.json").read_text()),
            json.loads((ROOT / f"protocol/body-reference/{name}.schema.json").read_text()),
            format_checker=jsonschema.FormatChecker(),
        )
    parsed = BodyStatus.model_validate_json(json.dumps(status()))
    assert parsed.battery.soc_percent is None and parsed.core_temperature_C is None
    for name, model in [("body-hello", BodyHello), ("body-status", BodyStatus)]:
        schema = model.model_json_schema()
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        assert json.loads((ROOT / f"protocol/{name}.schema.json").read_text()) == schema


@pytest.mark.parametrize(
    "field,value",
    [
        ("uptime_ms", True),
        ("safety_latched", "false"),
        ("safety_events_dropped", -1),
        ("core_temperature_C", float("nan")),
    ],
)
def test_bad_body_values_are_not_coerced(field, value):
    data = status()
    data[field] = value
    with pytest.raises(ValidationError):
        BodyStatus.model_validate_json(json.dumps(data))


@pytest.mark.parametrize(
    "options",
    [
        {"key": "wrong"},
        {"origin": "http://127.0.0.1:8000"},
        {"peer": "192.0.2.1"},
        {"query": b"token=unused"},
    ],
)
async def test_native_auth_denies_untrusted_transport(native_app, options):
    socket = NativeSocket(native_app)
    assert (await socket.open(**options))["type"] == "websocket.close"
    await socket.task
    assert not native_app.state.hub.sessions


async def test_disabled_endpoint_and_reserved_identity(tmp_path):
    app = create_app(Settings(data_dir=tmp_path))
    async with app.router.lifespan_context(app):
        socket = NativeSocket(app)
        assert (await socket.open())["type"] == "websocket.close"
        await socket.task
        assert (await get_ticket(app, IDENTITY)).status_code == 403
        # Even a preissued internal simulator ticket cannot claim the reserved prefix.
        legacy = Socket(app)
        legacy.ticket = app.state.tickets.issue(IDENTITY)
        await legacy.open()
        await legacy.send({"type": "hello", **legacy.ticket})
        assert (await legacy.receive())["type"] == "closed"
        await legacy.task


async def test_native_duplicate_identity_cannot_replace_session(native_app):
    async with native(native_app) as first:
        second = NativeSocket(native_app)
        await second.open()
        await second.send(hello())
        assert (await second.receive())["type"] == "closed"
        await second.task
        assert len(native_app.state.hub.sessions) == 1
        await first.send(first.event("ping", {}))
        await first.until("pong")


async def test_unknown_telemetry_is_preserved_and_cannot_authorize_motion(native_app):
    async with native(native_app) as socket:
        session = next(iter(native_app.state.hub.sessions.values()))
        assert (
            session.battery_percent is None
            and motion_block_reason(session) == "telemetry_missing_or_stale"
        )
        await socket.send(socket.event("body_status", status()))
        snap = await socket.until("device_snapshot", lambda m: m["payload"]["body"] is not None)
        assert (
            snap["payload"]["battery_percent"] is None and snap["payload"]["temperature_c"] is None
        )
        assert snap["payload"]["body"]["battery"]["temperature_C"] is None
        assert not snap["payload"]["device"]["motion_allowed"]
        await socket.send(socket.event("text_input", {"text": "摇尾巴"}, str(uuid4())))
        await socket.until("error", lambda m: m["payload"]["code"] == "action_unavailable")
        plan = await socket.until("behavior_plan")
        assert "暂不支持" in plan["payload"]["text"]
        assert not any(m["type"] == "action" for m in socket.history)


@pytest.mark.parametrize(
    "kind,payload",
    [
        ("device_status", {"connected": True, "safety_stop": False}),
        ("temperature_status", {"celsius": 20, "safety_stop": False}),
        ("battery_status", {"percent": 100, "charging": False}),
        ("action_request", {"name": "wag_tail"}),
        ("library_request", {"op": "memory_list"}),
        ("persona_update", {"warmth": 0.9}),
    ],
)
async def test_native_credentials_cannot_invoke_simulator_or_management(native_app, kind, payload):
    async with native(native_app) as socket:
        await socket.send(socket.event(kind, payload, str(uuid4())))
        await socket.until("error", lambda m: m["payload"]["code"] == "unsupported_event")
        session = next(iter(native_app.state.hub.sessions.values()))
        assert session.battery_percent is None and not session.pending_actions
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=native_app), base_url="http://127.0.0.1:8000"
        ) as client:
            response = await client.post(
                "/api/library/import",
                headers={
                    "x-session-id": str(session.session_id),
                    "authorization": "Bearer " + session.library_token,
                },
                content=b"x",
            )
            assert response.status_code == 401


async def ready(socket):
    await socket.send(socket.event("body_status", status(True)))
    await socket.until("device_snapshot", lambda m: m["payload"]["device"]["motion_allowed"])


async def test_action_clamping_real_receipt_and_unsupported_nod(native_app):
    async with native(native_app) as socket:
        await ready(socket)
        turn = str(uuid4())
        await socket.send(socket.event("text_input", {"text": "摇尾巴"}, turn))
        action = await socket.until("action")
        await socket.until("behavior_plan")
        assert action["payload"]["duration_ms"] <= 1200 and action["payload"]["intensity"] <= 0.3
        session = next(iter(native_app.state.hub.sessions.values()))
        assert session.companion.orchestrator.active is not None
        # Status is telemetry, including running/completed. Only correlated action_result completes.
        telemetry = status(True)
        telemetry["uptime_ms"] = 1001
        telemetry["action"].update(
            state="completed", source="brain", seq=1, command_id=action["message_id"]
        )
        await socket.send(socket.event("body_status", telemetry))
        await socket.until("device_snapshot", lambda m: m["payload"]["body"]["uptime_ms"] == 1001)
        assert session.companion.orchestrator.active is not None
        await socket.send(
            socket.event(
                "action_result", {"command_id": action["message_id"], "status": "completed"}, turn
            )
        )
        await socket.until("trace", lambda m: m["payload"]["stage"] == "action_completed")
        await socket.send(socket.event("text_input", {"text": "点头"}, str(uuid4())))
        await socket.until("error", lambda m: m["payload"]["code"] == "action_unavailable")
        await socket.until("behavior_plan")
        assert len([m for m in socket.history if m["type"] == "action"]) == 1


async def test_cancel_barrier_requires_matching_ack_then_allows_new_turn(native_app):
    async with native(native_app) as socket:
        await ready(socket)
        turn = str(uuid4())
        await socket.send(socket.event("text_input", {"text": "摇尾巴"}, turn))
        action = await socket.until("action")
        await socket.until("behavior_plan")
        await socket.send(socket.event("text_input", {"text": "你好"}, str(uuid4())))
        cancel = await socket.until("cancel")
        await socket.until("error", lambda m: m["payload"]["code"] == "cancellation_pending")
        session = next(iter(native_app.state.hub.sessions.values()))
        ack = {
            "cancel_id": cancel["message_id"],
            "scope": "action",
            "command_id": action["message_id"],
        }
        await socket.send(socket.event("cancel_ack", ack, str(uuid4())))
        await socket.until("error", lambda m: m["payload"]["code"] == "invalid_cancel_ack")
        assert session.pending_cancels
        await socket.send(socket.event("cancel_ack", ack, turn))
        await socket.until(
            "device_snapshot", lambda m: not m["payload"]["device"]["awaiting_cancel_ack"]
        )
        await socket.send(socket.event("text_input", {"text": "你好"}, str(uuid4())))
        await socket.until("behavior_plan")
        assert not session.pending_cancels


async def test_cancel_timeout_closes_and_old_session_cannot_replay(native_app):
    old = None
    async with native(native_app) as socket:
        await ready(socket)
        await socket.send(socket.event("text_input", {"text": "摇尾巴"}, str(uuid4())))
        await socket.until("action")
        await socket.until("behavior_plan")
        await socket.send(socket.event("text_input", {"text": "你好"}, str(uuid4())))
        await socket.until("cancel")
        old = socket.ticket["session_id"]
        assert (await socket.until("closed"))["code"] == 1011
    async with native(native_app) as fresh:
        assert fresh.ticket["session_id"] != old
        event = fresh.event("body_status", status(True))
        event["session_id"] = old
        await fresh.send(event)
        await fresh.until("error", lambda m: m["payload"]["code"] == "identity_mismatch")
        assert next(iter(native_app.state.hub.sessions.values())).body_status is None


@pytest.mark.parametrize("change", [{"session_epoch": 2}, {"uptime_ms": 999}, {"simulated": False}])
async def test_context_reboot_clock_or_mode_change_requires_new_connection(native_app, change):
    async with native(native_app) as socket:
        await ready(socket)
        value = status(True)
        value.update(change)
        await socket.send(socket.event("body_status", value))
        assert (await socket.until("closed"))["code"] == 1008


async def test_freshness_charging_and_safety_revocation(native_app):
    async with native(native_app) as socket:
        await ready(socket)
        session = next(iter(native_app.state.hub.sessions.values()))
        candidate = Action(name="wag_tail", duration_ms=3000, intensity=1)
        assert adjust_action(session, candidate).duration_ms == 1200
        for value in (None, "charging"):
            data = status(True)
            data["battery"]["charging_state"] = value or "unknown"
            session.body_status = BodyStatus.model_validate_json(json.dumps(data))
            session.charging = None if value is None else True
            with pytest.raises(PermissionError):
                adjust_action(session, candidate)
        session.charging = False
        session.body_status = BodyStatus.model_validate_json(json.dumps(status(True)))
        session.body_received_at = time.monotonic() - 6
        with pytest.raises(PermissionError):
            adjust_action(session, candidate)
        await ready(socket)
        await socket.send(socket.event("text_input", {"text": "摇尾巴"}, str(uuid4())))
        await socket.until("action")
        await socket.until("behavior_plan")
        data = status(True)
        data["safety_latched"] = True
        await socket.send(socket.event("body_status", data))
        await socket.until("cancel")
        snap = await socket.until("device_snapshot", lambda m: m["payload"]["safety_stop"])
        assert not snap["payload"]["device"]["motion_allowed"]
        assert session.companion.orchestrator.active is None


async def test_negotiated_audio_frames_are_split_and_output_only_is_independent():
    packets = []

    async def send(packet):
        packets.append(unpack_pcm(packet))

    output = AudioOutput(uuid4(), send, max_frame_bytes=640)
    await output.push(
        AudioChunk(data=b"\0" * 3200, sample_rate=16000, codec="pcm_s16le", simulated=True)
    )
    assert len(packets) == 5 and all(len(p.data) <= 640 for p in packets)
    assert [p.timestamp_ms for p in packets] == [0, 20, 40, 60, 80]
    for p in packets:
        output.acknowledge(p.sequence)
    await output.finish()
    value = hello()
    value["capabilities"]["input_pcm"] = False
    capabilities = BodyHello.model_validate_json(json.dumps(value)).capabilities
    assert capabilities.output_sample_rates == (16000, 24000) and not capabilities.input_pcm


async def test_adapter_blocks_oversized_or_unadvertised_downlink():
    profile = DeviceProfile(
        kind="body", capabilities=BodyHello.model_validate_json(json.dumps(hello())).capabilities
    )
    adapter = BodyAdapter(profile)
    with pytest.raises(ValueError):
        adapter.encode(
            {"type": "action", "payload": {"name": "nod", "duration_ms": 300, "intensity": 0.2}}
        )
    with pytest.raises(ValueError):
        adapter.encode({"type": "text_delta", "payload": {"text": "x" * 20000}})
    value = hello()
    value["capabilities"]["expressions"] = []
    caps = BodyHello.model_validate_json(json.dumps(value)).capabilities
    assert BodyAdapter(DeviceProfile(capabilities=caps)).encode({"type": "expression"}) is None


async def test_unsupported_action_text_and_speech_agree(native_app):
    spoken = []

    class RecordingTTS:
        async def stream(self, request):
            spoken.append(request.text)
            yield AudioChunk(data=b"", sample_rate=16000, codec="pcm_s16le", simulated=True)

    async with native(native_app) as socket:
        await ready(socket)
        session = next(iter(native_app.state.hub.sessions.values()))
        session.providers.tts = RecordingTTS()
        await socket.send(socket.event("text_input", {"text": "点头", "speak": True}, str(uuid4())))
        await socket.until("error", lambda m: m["payload"]["code"] == "action_unavailable")
        plan = await socket.until("behavior_plan")
        assert "暂不支持" in plan["payload"]["text"] and any("暂不支持" in text for text in spoken)
        assert not any("已提交" in text for text in spoken)


async def test_unadvertised_tts_rate_falls_back_to_complete_text(native_app):
    class UnsupportedRateTTS:
        async def stream(self, request):
            yield AudioChunk(data=b"\0" * 320, sample_rate=48000, codec="pcm_s16le", simulated=True)

    async with native(native_app) as socket:
        session = next(iter(native_app.state.hub.sessions.values()))
        session.providers.tts = UnsupportedRateTTS()
        await socket.send(socket.event("text_input", {"text": "你好", "speak": True}, str(uuid4())))
        await socket.until("error", lambda m: m["payload"]["code"] == "tts_unavailable")
        plan = await socket.until("behavior_plan")
        assert plan["payload"]["text"].startswith("[Mock]")
        assert not any(
            m["type"] == "speech_audio" and m["payload"]["state"] == "start" for m in socket.history
        )


async def test_motion_remains_opt_in_and_latched_events_revoke_requests(native_app):
    from dataclasses import replace

    async with native(native_app) as socket:
        await ready(socket)
        session = next(iter(native_app.state.hub.sessions.values()))
        session.profile = replace(session.profile, allow_motion_requests=False)
        with pytest.raises(PermissionError):
            adjust_action(session, Action(name="wag_tail"))
        session.profile = replace(session.profile, allow_motion_requests=True)
        data = status(True)
        data["safety_events"] = [
            {"event_id": 1, "code": "hardware_trip", "latched": True, "device_time_ms": 999}
        ]
        await socket.send(socket.event("body_status", data))
        await socket.until("device_snapshot", lambda m: m["payload"]["safety_stop"])
        with pytest.raises(PermissionError):
            adjust_action(session, Action(name="wag_tail"))


async def test_native_body_omits_simulator_provider_services(native_app):
    async with native(native_app) as socket:
        assert "provider_services" not in socket.ticket
        snapshot = next(m for m in socket.history if m["type"] == "device_snapshot")
        assert "provider_services" not in snapshot["payload"]
        persona = snapshot["payload"]["companion"]["persona"]
        assert "prompt_style" not in persona and "custom_prompt" not in persona
    async with connected(native_app) as sim:
        hello_message = next(m for m in sim.history if m["type"] == "hello")
        assert "provider_services" in hello_message
        snapshot = next(m for m in sim.history if m["type"] == "device_snapshot")
        assert "provider_services" in snapshot["payload"]
        persona = snapshot["payload"]["companion"]["persona"]
        assert persona["prompt_style"] == "healing" and persona["custom_prompt"] == ""
