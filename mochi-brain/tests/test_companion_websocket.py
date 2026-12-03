"""Phase 4 controls use the production handshake, validation and event bus."""

from uuid import UUID, uuid4

import pytest
from test_websocket import Socket, connected, get_ticket

from app.config import ProviderSettings, Settings
from app.gateway.frames import CompanionTickEvent
from app.gateway.messages import Action
from app.main import create_app
from app.persona.engine import PersonaConfig


@pytest.fixture
async def app(tmp_path):
    instance = create_app(Settings(data_dir=tmp_path, provider=ProviderSettings(mock_delay_s=0.03)))
    async with instance.router.lifespan_context(instance):
        yield instance


async def snapshot(socket, predicate=lambda _: True):
    return (await socket.until("device_snapshot", lambda m: predicate(m["payload"])))["payload"]


async def update(socket, kind, payload, predicate=lambda _: True):
    await socket.send(socket.event(kind, payload))
    return await snapshot(socket, predicate)


async def test_controls_patch_merge_decay_and_reconnect_persistence(app):
    async with connected(app, "durable") as socket:
        persona = PersonaConfig(
            warmth=0.35, initiative=0.9, response_length="detailed"
        ).model_dump()
        state = await update(
            socket, "persona_update", persona, lambda s: s["companion"]["persona"]["warmth"] == 0.35
        )
        initial = state["companion"]["emotion"]
        await update(
            socket,
            "companion_settings",
            {"night_rest": False},
            lambda s: not s["companion"]["preferences"]["night_rest"],
        )
        await update(
            socket,
            "companion_settings",
            {"do_not_disturb": True},
            lambda s: s["companion"]["preferences"]["do_not_disturb"],
        )
        await socket.send(socket.event("touch", {"area": "head", "strength": 1}, str(uuid4())))
        touched = await snapshot(
            socket, lambda s: s["companion"]["emotion"]["interactions"] > initial["interactions"]
        )
        assert touched["provider_calls"] == 0
        assert touched["companion"]["emotion"]["affinity"] > initial["affinity"]
        await update(
            socket, "scene_update", {"name": "rest"}, lambda s: s["companion"]["scene"] == "rest"
        )
        # Touch transient ends independently; no wall-clock sleep required for a decay assertion.
        state = await update(
            socket,
            "idle_advance",
            {"seconds": 900},
            lambda s: (
                s["companion"]["emotion"]["valence"] < touched["companion"]["emotion"]["valence"]
            ),
        )
        assert state["companion"]["last_notice"] is None
        assert not state["companion"]["preferences"]["night_rest"]
        saved_affinity = state["companion"]["emotion"]["affinity"]
    async with connected(app, "durable") as socket:
        state = socket.history[-1]["payload"]
        assert state["companion"]["persona"] == persona
        assert state["companion"]["preferences"]["do_not_disturb"]
        assert not state["companion"]["preferences"]["night_rest"]
        assert state["companion"]["emotion"]["affinity"] == pytest.approx(saved_affinity, abs=0.001)
        assert state["companion"]["scene"] == "normal"
        state = await update(
            socket, "persona_reset", {}, lambda s: s["companion"]["persona"]["warmth"] == 0.8
        )
        assert state["companion"]["persona"] == state["companion"]["persona_defaults"]
    async with connected(app, "separate") as socket:
        assert socket.history[-1]["payload"]["companion"]["persona"]["warmth"] == 0.8


async def test_idle_initiatives_and_study_respect_dnd_and_do_not_call_llm(app):
    async with connected(app) as socket:
        await update(
            socket,
            "companion_settings",
            {"night_rest": False},
            lambda s: not s["companion"]["preferences"]["night_rest"],
        )
        await socket.send(socket.event("idle_advance", {"seconds": 900}))
        notice = await socket.until(
            "companion_notice", lambda m: m["payload"]["kind"] == "greeting"
        )
        assert "按你的节奏" in notice["payload"]["text"]
        action = await socket.until("action")
        assert action["payload"]["name"] == "blink_request"
        await update(
            socket,
            "companion_settings",
            {"do_not_disturb": True},
            lambda s: s["companion"]["preferences"]["do_not_disturb"],
        )
        cancel = next(m for m in socket.history if m["type"] == "cancel")
        assert (
            cancel["payload"]["scope"] == "action"
            and cancel["payload"]["command_id"] == action["message_id"]
        )
        count = sum(m["type"] == "companion_notice" for m in socket.history)
        state = await update(socket, "idle_advance", {"seconds": 900})
        assert sum(m["type"] == "companion_notice" for m in socket.history) == count
        assert state["provider_calls"] == 0 and state["companion"]["active_action"] is None
        await update(
            socket,
            "companion_settings",
            {"do_not_disturb": False, "study_interval_minutes": 1},
            lambda s: not s["companion"]["preferences"]["do_not_disturb"],
        )
        await update(
            socket, "scene_update", {"name": "study"}, lambda s: s["companion"]["scene"] == "study"
        )
        await socket.send(socket.event("idle_advance", {"seconds": 60}))
        assert (await socket.until("companion_notice"))["payload"]["kind"] == "study"
        assert (await snapshot(socket))["provider_calls"] == 0


async def test_motion_timeout_is_scoped_and_cannot_cancel_dialogue(app):
    async with connected(app) as socket:
        turn = str(uuid4())
        await socket.send(socket.event("text_input", {"text": "为什么要做边界测试？"}, turn))
        await snapshot(socket, lambda s: s["active_turn"] == turn)
        action_turn = str(uuid4())
        await socket.send(
            socket.event("action_request", {"name": "nod", "duration_ms": 100}, action_turn)
        )
        action = await socket.until("action")
        session = app.state.hub.sessions[UUID(socket.ticket["session_id"])]
        await app.state.bus.publish(
            CompanionTickEvent(
                device_id=session.device_id,
                session_id=session.session_id,
                turn_id=uuid4(),
                payload={"seconds": 3},
            )
        )
        cancel = await socket.until("cancel")
        assert cancel["payload"]["scope"] == "action" and cancel["turn_id"] == action_turn
        assert cancel["payload"]["command_id"] == action["message_id"]
        reply = await socket.until("behavior_plan")
        assert reply["turn_id"] == turn and reply["payload"]["voice_style"] == "neutral"
        assert (await snapshot(socket, lambda s: s["active_turn"] is None))["provider_calls"] == 1
        await socket.send(
            socket.event(
                "action_result",
                {"command_id": action["message_id"], "status": "completed"},
                action_turn,
            )
        )
        state = await snapshot(socket)
        assert state["companion"]["last_action_result"] == "timeout"
        assert not any(m["type"] == "error" for m in socket.history)


async def test_invalid_controls_busy_fastforward_and_safety_gate(app):
    async with connected(app) as socket:
        await socket.send(socket.event("persona_update", {"warmth": 2}))
        assert (await socket.until("error"))["payload"]["code"] == "invalid_message"
        await socket.send(socket.event("action_request", {"name": "wag_tail"}, str(uuid4())))
        await socket.until("action")
        await socket.send(socket.event("idle_advance", {"seconds": 60}))
        assert (await socket.until("error"))["payload"]["code"] == "device_busy"
        await update(socket, "temperature_status", {"celsius": 50}, lambda s: s["safety_stop"])
        state = (
            await snapshot(socket)
            if socket.history[-1]["type"] != "device_snapshot"
            else socket.history[-1]["payload"]
        )
        assert state["state"] == "SAFETY_STOP" and state["companion"]["active_action"] is None
        session = app.state.hub.sessions[UUID(socket.ticket["session_id"])]
        with pytest.raises(PermissionError):
            app.state.hub.request_motion(session, Action(name="nod"), uuid4())


async def test_two_preissued_tickets_cannot_attach_same_device(app):
    first = (await get_ticket(app, "duplicate")).json()
    second = (await get_ticket(app, "duplicate")).json()
    one, two = Socket(app), Socket(app)
    try:
        await one.open()
        await one.send({"type": "hello", **first})
        await one.until("hello")
        assert (await get_ticket(app, "duplicate")).status_code == 409
        await two.open()
        await two.send({"type": "hello", **second})
        assert (await two.receive())["type"] == "closed"
    finally:
        await one.close()
        await two.task


async def test_corrupt_profile_closes_cleanly_without_replacing_saved_data(app):
    async with connected(app, "corrupt"):
        pass
    store = app.state.hub.store
    store.connection.execute("UPDATE companion_profiles SET version=99 WHERE device_id='corrupt'")
    store.connection.commit()
    socket = Socket(app)
    ticket = (await get_ticket(app, "corrupt")).json()
    await socket.open()
    await socket.send({"type": "hello", **ticket})
    assert (await socket.receive()) == {"type": "closed", "code": 1011}
    await socket.task
    row = store.connection.execute(
        "SELECT version FROM companion_profiles WHERE device_id='corrupt'"
    ).fetchone()
    assert row == (99,)
