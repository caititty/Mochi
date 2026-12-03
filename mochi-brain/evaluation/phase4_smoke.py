"""Real TCP regression for durable scalar profiles and autonomous behavior controls."""

import asyncio
import json
from datetime import UTC, datetime
from uuid import uuid4

import httpx
from phase2_smoke import main
from websockets.asyncio.client import connect

from app.persona.engine import PersonaConfig


async def verify(base: str):
    device = "phase4-" + uuid4().hex[:8]
    async with httpx.AsyncClient(base_url=base, trust_env=False) as client:
        health = (await client.get("/health")).json()
        assert health["phase"] >= 4
        assert (await client.get("/")).status_code == 200
        ticket = (await client.post("/api/device-session", json={"device_id": device})).json()
        frames = 0

        async def send(ws, kind, payload, turn=None):
            await ws.send(
                json.dumps(
                    {
                        "protocol_version": "0.1-draft",
                        "device_id": device,
                        "session_id": ticket["session_id"],
                        "turn_id": turn,
                        "message_id": str(uuid4()),
                        "timestamp": datetime.now(UTC).isoformat(),
                        "type": kind,
                        "payload": payload,
                    }
                )
            )

        async def until(ws, kind, predicate=lambda _: True):
            nonlocal frames
            for _ in range(150):
                message = json.loads(await asyncio.wait_for(ws.recv(), 3))
                frames += 1
                assert message["type"] != "error", message
                if message["type"] == kind and predicate(message.get("payload", {})):
                    return message
            raise AssertionError("Missing expected companion event")

        url = base.replace("http", "ws") + "/ws/device"
        async with connect(url, origin=base) as ws:
            await ws.send(json.dumps({"type": "hello", **ticket}))
            await until(ws, "hello")
            initial = (await until(ws, "device_snapshot"))["payload"]["companion"]["emotion"]
            persona = PersonaConfig(warmth=0.45, initiative=1, response_length="short").model_dump()
            await send(ws, "persona_update", persona)
            await until(
                ws, "device_snapshot", lambda s: s["companion"]["persona"]["warmth"] == 0.45
            )
            await send(ws, "companion_settings", {"night_rest": False})
            await until(
                ws, "device_snapshot", lambda s: not s["companion"]["preferences"]["night_rest"]
            )
            await send(ws, "interaction_feedback", {"signal": "feedback_positive"})
            raised = (await until(ws, "device_snapshot"))["payload"]["companion"]["emotion"]
            assert raised["valence"] > initial["valence"]
            await send(ws, "idle_advance", {"seconds": 900})
            await until(ws, "companion_notice", lambda p: p["kind"] == "greeting")
            motion = await until(ws, "action")
            await send(ws, "companion_settings", {"do_not_disturb": True})
            cancel = await until(ws, "cancel")
            assert cancel["payload"]["scope"] == "action"
            assert cancel["payload"]["command_id"] == motion["message_id"]
            status = (
                await until(
                    ws, "device_snapshot", lambda s: s["companion"]["preferences"]["do_not_disturb"]
                )
            )["payload"]
            assert status["provider_calls"] == 0
            assert status["companion"]["emotion"]["valence"] < raised["valence"]
            await send(ws, "text_input", {"text": "现在几点"}, str(uuid4()))
            plan = (await until(ws, "behavior_plan"))["payload"]
            assert "北京时间" in plan["text"] and plan["voice_style"] == "neutral"
            await until(ws, "device_snapshot", lambda s: s["active_turn"] is None)
        # Allow the route to finish its disconnect save before requesting the next ticket.
        for _ in range(20):
            response = await client.post("/api/device-session", json={"device_id": device})
            if response.status_code == 200:
                break
            assert response.status_code == 409
            await asyncio.sleep(0.02)
        ticket = response.json()
        async with connect(url, origin=base) as ws:
            await ws.send(json.dumps({"type": "hello", **ticket}))
            await until(ws, "hello")
            restored = (await until(ws, "device_snapshot"))["payload"]["companion"]
            assert restored["persona"] == persona
            assert restored["preferences"]["do_not_disturb"]
            assert not restored["preferences"]["night_rest"]
            assert restored["scene"] == "normal"
        return {
            "health": health,
            "websocket": "passed",
            "received_frames": frames,
            "checks": [
                "persona_update",
                "feedback_update",
                "time_decay",
                "autonomous_greeting",
                "blink_request",
                "dnd_scoped_cancel",
                "zero_model_calls_for_idle",
                "explicit_question_during_dnd",
                "reconnect_profile_restore",
            ],
            "note": "Simulated emotion and virtual Body; no real API or hardware benchmark",
        }


if __name__ == "__main__":
    main(verify, "phase4")
