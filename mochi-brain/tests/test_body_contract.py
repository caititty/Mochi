"""Externally reusable vectors; schema validation is independent of runtime validation."""

import json
from uuid import uuid4

import pytest
from test_body import native, ready, status
from test_body import native_app as native_app

from evaluation.body_contract import MANIFEST, check_vectors, load_vectors, manifest


@pytest.fixture(scope="module")
def contract_results():
    return {case["id"]: case for case in check_vectors()["cases"]}


@pytest.mark.parametrize(
    "identity", [case["id"] for group in ("cases", "pcm_cases") for case in load_vectors()[group]]
)
def test_portable_contract_vector_matches_independent_validators(contract_results, identity):
    assert contract_results[identity]["passed"], contract_results[identity]


def test_exported_draft_manifest_matches_current_files():
    assert json.loads(MANIFEST.read_text()) == manifest()
    assert not manifest()["protocol_frozen"] and not manifest()["joint_confirmation"]


@pytest.mark.parametrize("scenario", load_vectors()["session_cases"], ids=lambda case: case["id"])
async def test_stateful_contract_scenario(native_app, scenario):
    async with native(native_app) as socket:
        await ready(socket)
        session = next(iter(native_app.state.hub.sessions.values()))
        if "patch" in scenario:
            payload = status(True)
            payload.update(scenario["patch"])
            await socket.send(socket.event("body_status", payload))
            assert (await socket.until("closed"))["code"] == scenario["close_code"]
            return
        kind = scenario["kind"]
        if kind == "old-session":
            event = socket.event("body_status", status(True))
            event["session_id"] = str(uuid4())
            await socket.send(event)
            await socket.until("error", lambda m: m["payload"]["code"] == scenario["error"])
            assert session.body_uptime_ms == 1000 and not session.closed.is_set()
            return
        if kind == "unknown-action":
            await socket.send(
                socket.event(
                    "action_result",
                    {"command_id": str(uuid4()), "status": "completed"},
                    str(uuid4()),
                )
            )
            await socket.until("error", lambda m: m["payload"]["code"] == scenario["error"])
            assert not session.closed.is_set()
            return
        turn = str(uuid4())
        await socket.send(socket.event("text_input", {"text": "摇尾巴"}, turn))
        action = await socket.until("action")
        await socket.until("behavior_plan")
        await socket.send(socket.event("text_input", {"text": "你好"}, str(uuid4())))
        cancel = await socket.until("cancel")
        await socket.until("error", lambda m: m["payload"]["code"] == "cancellation_pending")
        if kind == "cancel-timeout":
            assert (await socket.until("closed"))["code"] == scenario["close_code"]
            return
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
