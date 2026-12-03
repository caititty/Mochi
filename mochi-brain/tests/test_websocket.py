"""Exercise the actual ASGI WebSocket route without a deprecated TestClient."""

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest

from app.config import ProviderSettings, Settings
from app.gateway.session import DeviceSession
from app.gateway.websocket import ClientHello, TicketStore
from app.main import create_app
from app.providers.registry import create_mock_providers


class Socket:
    def __init__(self, app, origin="http://127.0.0.1:8000"):
        self.app, self.origin = app, origin
        self.incoming, self.outgoing = asyncio.Queue(), asyncio.Queue()
        self.history = []
        self.ticket = None

    async def open(self, *, peer="127.0.0.1"):
        scope = {
            "type": "websocket",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1",
            "scheme": "ws",
            "path": "/ws/device",
            "raw_path": b"/ws/device",
            "query_string": b"",
            "root_path": "",
            "headers": [(b"host", b"127.0.0.1:8000"), (b"origin", self.origin.encode())],
            "client": (peer, 12345),
            "server": ("127.0.0.1", 8000),
            "subprotocols": [],
        }
        self.task = asyncio.create_task(self.app(scope, self.incoming.get, self.outgoing.put))
        await self.incoming.put({"type": "websocket.connect"})
        return await asyncio.wait_for(self.outgoing.get(), 1)

    async def send(self, value):
        await self.incoming.put({"type": "websocket.receive", "text": json.dumps(value)})

    async def receive(self):
        frame = await asyncio.wait_for(self.outgoing.get(), 1)
        if frame["type"] == "websocket.close":
            return {"type": "closed", "code": frame["code"]}
        value = json.loads(frame["text"])
        self.history.append(value)
        return value

    async def until(self, kind, predicate=lambda _: True):
        for _ in range(100):
            message = await self.receive()
            if message["type"] == kind and predicate(message):
                return message
            assert message["type"] != "closed", message
        raise AssertionError("Expected message not received")

    def event(self, kind, payload, turn=None):
        return {
            "protocol_version": "0.1-draft",
            "device_id": self.ticket["device_id"],
            "session_id": self.ticket["session_id"],
            "turn_id": turn,
            "message_id": str(uuid4()),
            "timestamp": datetime.now(UTC).isoformat(),
            "type": kind,
            "payload": payload,
        }

    async def close(self):
        await self.incoming.put({"type": "websocket.disconnect", "code": 1000})
        await asyncio.wait_for(self.task, 2)


@pytest.fixture
async def app(tmp_path):
    app = create_app(Settings(data_dir=tmp_path, provider=ProviderSettings(mock_delay_s=0.03)))
    async with app.router.lifespan_context(app):
        yield app


async def get_ticket(app, device="test-mochi", origin=None):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
    ) as client:
        return await client.post(
            "/api/device-session",
            json={"device_id": device},
            headers={"Origin": origin} if origin else {},
        )


@asynccontextmanager
async def connected(app, device="test-mochi"):
    socket = Socket(app)
    socket.ticket = (await get_ticket(app, device)).json()
    assert (await socket.open())["type"] == "websocket.accept"
    await socket.send({"type": "hello", **socket.ticket})
    hello = await socket.until("hello")
    assert hello["session_id"] == socket.ticket["session_id"]
    await socket.until("device_snapshot")
    try:
        yield socket
    finally:
        await socket.close()


async def test_text_roundtrip_uses_provider_and_turn(app):
    async with connected(app) as socket:
        turn = str(uuid4())
        await socket.send(socket.event("text_input", {"text": "你好"}, turn))
        reply = await socket.until("behavior_plan")
        assert reply["turn_id"] == turn and reply["simulated"]
        assert reply["payload"]["text"].startswith("[Mock]")
        status = await socket.until(
            "device_snapshot", lambda m: m["payload"]["active_turn"] is None
        )
        assert status["payload"]["provider_calls"] == 1
        assert status["payload"]["last_response_ms"] > 0
        assert status["payload"]["estimated_output_tokens"] > 0


async def test_touch_and_action_do_not_call_model_and_confirm_action(app):
    async with connected(app) as socket:
        await socket.send(socket.event("touch", {"area": "head"}, str(uuid4())))
        assert (await socket.until("expression"))["payload"]["name"] == "smile"
        status = await socket.until("device_snapshot")
        assert status["payload"]["state"] == "TOUCH_REACTION"
        assert status["payload"]["provider_calls"] == 0
        turn = str(uuid4())
        await socket.send(socket.event("action_request", {"name": "wag_tail"}, turn))
        command = await socket.until("action")
        next_turn = str(uuid4())
        await socket.send(socket.event("action_request", {"name": "nod"}, next_turn))
        await socket.until(
            "device_snapshot", lambda m: m["payload"]["companion"]["queued_actions"] == 1
        )
        await socket.send(
            socket.event(
                "action_result",
                {
                    "command_id": command["message_id"],
                    "status": "completed",
                },
                turn,
            )
        )
        await socket.until("trace", lambda m: m["payload"]["stage"] == "action_completed")
        next_command = await socket.until("action")
        assert next_command["payload"]["name"] == "nod"
        await socket.send(
            socket.event(
                "action_result",
                {"command_id": next_command["message_id"], "status": "completed"},
                next_turn,
            )
        )
        await socket.until("trace", lambda m: m["payload"]["stage"] == "action_completed")
        session = next(iter(app.state.hub.sessions.values()))
        assert session.providers.policy.total_calls == 0 and not session.pending_actions


async def test_provider_failure_reports_sanitized_error_and_recovers_state(app):
    async with connected(app) as socket:
        session = next(iter(app.state.hub.sessions.values()))

        class FailingLLM:
            async def stream(self, request):
                raise RuntimeError("secret-provider-response")
                yield  # This is intentionally an async generator.

        session.providers.llm = FailingLLM()
        await socket.send(socket.event("text_input", {"text": "fixture"}, str(uuid4())))
        error = await socket.until("error")
        assert error["payload"]["code"] == "provider_unavailable"
        assert "secret-provider-response" not in json.dumps(error)
        status = await socket.until(
            "device_snapshot", lambda m: m["payload"]["active_turn"] is None
        )
        assert status["payload"]["state"] == "IDLE"


async def test_duplicate_event_is_not_executed_twice(app):
    async with connected(app) as socket:
        event = socket.event("text_input", {"text": "once"}, str(uuid4()))
        await socket.send(event)
        await socket.send(event)
        receipt = await socket.until(
            "event_receipt", lambda m: m["payload"]["status"] == "duplicate"
        )
        assert receipt["payload"]["event_id"] == event["message_id"]
        await socket.until("behavior_plan")
        assert next(iter(app.state.hub.sessions.values())).providers.policy.total_calls == 1


async def test_new_turn_cancels_old_turn_without_late_reply(app):
    async with connected(app) as socket:
        old, new = str(uuid4()), str(uuid4())
        await socket.send(socket.event("text_input", {"text": "old"}, old))
        await socket.until("trace", lambda m: m["payload"]["stage"] == "provider_started")
        await socket.send(socket.event("text_input", {"text": "new"}, new))
        cancel = await socket.until("cancel")
        assert cancel["turn_id"] == old
        reply = await socket.until("behavior_plan")
        assert reply["turn_id"] == new
        assert not any(m["type"] == "behavior_plan" and m["turn_id"] == old for m in socket.history)
        p = next(iter(app.state.hub.sessions.values())).providers
        assert p.policy.records[0].status == "cancelled"


async def test_interrupt_and_stale_interrupt(app):
    async with connected(app) as socket:
        turn = str(uuid4())
        await socket.send(socket.event("text_input", {"text": "interrupt"}, turn))
        await socket.until("trace", lambda m: m["payload"]["stage"] == "provider_started")
        await socket.send(socket.event("interrupt", {"reason": "user"}, turn))
        assert (await socket.until("cancel"))["turn_id"] == turn
        await socket.until("device_snapshot", lambda m: m["payload"]["active_turn"] is None)
        await socket.send(socket.event("interrupt", {"reason": "user"}, turn))
        assert (await socket.until("error"))["payload"]["code"] == "stale_turn"


async def test_safety_stop_cancels_and_latches_until_explicit_reset(app):
    async with connected(app) as socket:
        await socket.send(socket.event("text_input", {"text": "old"}, str(uuid4())))
        await socket.until("trace", lambda m: m["payload"]["stage"] == "provider_started")
        await socket.send(socket.event("temperature_status", {"celsius": 50}))
        await socket.until("cancel")
        status = await socket.until("device_snapshot", lambda m: m["payload"]["safety_stop"])
        assert status["payload"]["state"] == "SAFETY_STOP"
        await socket.send(socket.event("text_input", {"text": "blocked"}, str(uuid4())))
        assert (await socket.until("error"))["payload"]["code"] == "device_unavailable"
        await socket.send(socket.event("temperature_status", {"celsius": 28}))
        status = await socket.until(
            "device_snapshot", lambda m: m["payload"]["temperature_c"] == 28
        )
        assert status["payload"]["safety_stop"]
        await socket.send(socket.event("device_status", {"connected": True, "safety_stop": False}))
        await socket.until("device_snapshot", lambda m: not m["payload"]["safety_stop"])
        await socket.send(socket.event("text_input", {"text": "recovered"}, str(uuid4())))
        await socket.until("behavior_plan")


async def test_low_battery_blocks_actions_but_reports_charging(app):
    async with connected(app) as socket:
        await socket.send(socket.event("battery_status", {"percent": 5, "charging": True}))
        status = await socket.until("device_snapshot")
        assert status["payload"]["charging"]
        await socket.send(socket.event("action_request", {"name": "wag_tail"}, str(uuid4())))
        assert (await socket.until("error"))["payload"]["code"] == "low_battery"


@pytest.mark.parametrize("case", ["identity", "missing", "gpio", "expired"])
async def test_bad_frames_rejected_without_provider_calls(app, case):
    async with connected(app) as socket:
        event = socket.event("text_input", {"text": "not executed"}, str(uuid4()))
        expected = "invalid_message"
        if case == "identity":
            event["session_id"], expected = str(uuid4()), "identity_mismatch"
        elif case == "missing":
            del event["message_id"]
        elif case == "gpio":
            event["type"], event["payload"] = "action_request", {"name": "gpio", "pwm": 99}
        else:
            event["timestamp"] = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
            expected = "expired_event"
        await socket.send(event)
        assert (await socket.until("error"))["payload"]["code"] == expected
        assert next(iter(app.state.hub.sessions.values())).providers.policy.total_calls == 0
        await socket.send(socket.event("ping", {}))
        await socket.until("pong")


async def test_reconnect_has_new_session_and_cannot_receive_old_reply(app):
    async with connected(app) as old:
        await old.send(old.event("text_input", {"text": "old"}, str(uuid4())))
        await old.until("trace", lambda m: m["payload"]["stage"] == "provider_started")
        old_event = old.event("touch", {"area": "head"}, str(uuid4()))
    assert not app.state.hub.sessions
    async with connected(app) as new:
        assert new.ticket["session_id"] != old.ticket["session_id"]
        await new.send(old_event)
        assert (await new.until("error"))["payload"]["code"] == "identity_mismatch"
        await new.send(new.event("ping", {}))
        await new.until("pong")
        assert not any(m["type"] == "behavior_plan" for m in new.history)


async def test_device_sessions_have_separate_usage(app):
    async with connected(app, "first") as first, connected(app, "second") as second:
        await first.send(first.event("text_input", {"text": "one"}, str(uuid4())))
        await first.until("behavior_plan")
        await second.send(second.event("touch", {"area": "back"}, str(uuid4())))
        status = await second.until("device_snapshot")
        assert status["payload"]["provider_calls"] == 0


async def test_cross_origin_ticket_and_websocket_rejected(app):
    response = await get_ticket(app, origin="https://untrusted.invalid")
    assert response.status_code == 403
    socket = Socket(app, origin="https://untrusted.invalid")
    assert (await socket.open())["type"] == "websocket.close"
    await socket.close()


@pytest.mark.parametrize("binary", [False, True])
async def test_oversized_or_binary_frame_closes_session(app, binary):
    async with connected(app) as socket:
        frame = {"type": "websocket.receive"}
        frame["bytes" if binary else "text"] = b"not-enabled-opus" if binary else "x" * 65537
        await socket.incoming.put(frame)
        await socket.until("closed")
        assert not app.state.hub.sessions


async def test_malformed_json_reports_error_but_connection_recovers(app):
    async with connected(app) as socket:
        await socket.incoming.put({"type": "websocket.receive", "text": "{"})
        assert (await socket.until("error"))["payload"]["code"] == "invalid_message"
        await socket.send(socket.event("ping", {}))
        await socket.until("pong")


async def test_invalid_or_reused_ticket_rejected(app):
    async with connected(app) as socket:
        ticket = socket.ticket.copy()
    new = Socket(app)
    await new.open()
    await new.send({"type": "hello", **ticket})
    assert (await new.receive())["type"] == "closed"
    await new.close()


def test_ticket_expiry_and_bounded_output_queue():
    store = TicketStore()
    ticket = store.issue("test")
    original = store.pending[ticket["token"]]
    store.pending[ticket["token"]] = (original[0], original[1], 0)
    assert not store.consume(ClientHello(type="hello", **ticket))
    session = DeviceSession("test", uuid4(), create_mock_providers(ProviderSettings()))
    for _ in range(65):
        session.status()
    assert session.closed.is_set() and session.outgoing.qsize() == 64
