"""Real WebSocket PCM fixture, mock inference, and playback-credit acknowledgement.

This client acknowledges receipt immediately; it does not simulate acoustic playback.
"""

import asyncio
import json
import struct
from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
from phase2_smoke import main
from websockets.asyncio.client import connect

from app.speech.pcm import PCMFrame, pack_pcm, unpack_pcm


async def verify(base: str):
    async with httpx.AsyncClient(base_url=base, trust_env=False) as client:
        assert (await client.get("/")).status_code == 200
        health = (await client.get("/health")).json()
        assert health["phase"] >= 3
        ticket = (
            await client.post("/api/device-session", json={"device_id": "speech-smoke"})
        ).json()
    async with connect(base.replace("http", "ws") + "/ws/device", origin=base) as ws:
        await ws.send(json.dumps({"type": "hello", **ticket, "audio_envelope": "mochi-pcm-v1"}))
        assert json.loads(await ws.recv())["audio_envelope"] == "mochi-pcm-v1"
        audio, deltas, messages = [], [], []

        async def send(kind, payload, turn=None):
            await ws.send(
                json.dumps(
                    {
                        "protocol_version": "0.1-draft",
                        "device_id": ticket["device_id"],
                        "session_id": ticket["session_id"],
                        "turn_id": turn,
                        "message_id": str(uuid4()),
                        "timestamp": datetime.now(UTC).isoformat(),
                        "type": kind,
                        "payload": payload,
                    }
                )
            )

        async def until(kind, predicate=lambda _: True):
            for _ in range(200):
                raw = await asyncio.wait_for(ws.recv(), 3)
                if isinstance(raw, bytes):
                    frame = unpack_pcm(raw)
                    assert not any(frame.data)
                    audio.append(frame)
                    await send("audio_ack", {"sequence": frame.sequence}, str(frame.turn_id))
                    continue
                message = json.loads(raw)
                messages.append(message)
                if message["type"] == "text_delta":
                    deltas.append(message)
                if message["type"] == kind and predicate(message):
                    return message
            raise AssertionError("Missing expected speech event")

        await until("device_snapshot")
        turn = str(uuid4())
        await send(
            "voice_input", {"state": "start", "codec": "pcm_s16le", "source": "fixture"}, turn
        )
        await until("audio_input_status")
        for sequence in range(2):
            await ws.send(
                pack_pcm(
                    PCMFrame(UUID(turn), sequence, sequence * 60, struct.pack("<h", 4000) * 960)
                )
            )
        await send("voice_input", {"state": "stop", "codec": "pcm_s16le"}, turn)
        transcript = await until("transcript")
        assert transcript["payload"]["source"] == "mock"
        plan = await until("behavior_plan")
        assert plan["turn_id"] == turn and len(audio) == 6 and deltas
        status = await until("device_snapshot", lambda m: m["payload"]["active_turn"] is None)
        stats = status["payload"]
        assert stats["first_audio_ms"] is not None and stats["asr_ms"] is not None
        calls = stats["provider_calls"]
        local = str(uuid4())
        await send("text_input", {"text": "现在几点"}, local)
        response = await until("behavior_plan")
        assert (
            response["payload"]["source"] == "local" and "北京时间" in response["payload"]["text"]
        )
        status = await until("device_snapshot", lambda m: m["payload"]["active_turn"] is None)
        assert status["payload"]["provider_calls"] == calls
        return {
            "health": health,
            "websocket_pcm": "passed",
            "pcm_frames": len(audio),
            "streamed_text_chunks": len(deltas),
            "mock_provider_calls": calls,
            "checks": [
                "pcm_vad_asr",
                "agent_routing",
                "streaming_text",
                "sentence_tts",
                "turn_tagged_audio",
                "playback_credits",
                "local_tool_without_llm",
            ],
            "timings_ms": {k: stats[k] for k in ("first_token_ms", "first_audio_ms", "asr_ms")},
            "note": "Synthetic PCM, fixed Mock ASR, silent Mock TTS; no acoustic/model benchmark",
        }


if __name__ == "__main__":
    main(verify, "phase3")
