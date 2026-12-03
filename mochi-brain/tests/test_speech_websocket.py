import asyncio
import json
import struct
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import pytest
from test_websocket import Socket, get_ticket

from app.config import ProviderSettings, Settings
from app.main import create_app
from app.providers.policy import ProviderError
from app.speech.pcm import PCMFrame, pack_pcm, unpack_pcm


class AudioSocket(Socket):
    def __init__(self, app, auto_ack=True):
        super().__init__(app)
        self.auto_ack = auto_ack

    async def receive(self):
        frame = await asyncio.wait_for(self.outgoing.get(), 2)
        if frame["type"] == "websocket.close":
            return {"type": "closed", "code": frame["code"]}
        if "bytes" in frame:
            pcm = unpack_pcm(frame["bytes"])
            if self.auto_ack:
                await self.send(
                    self.event("audio_ack", {"sequence": pcm.sequence}, str(pcm.turn_id))
                )
            value = {
                "type": "pcm",
                "turn_id": str(pcm.turn_id),
                "sequence": pcm.sequence,
                "silent": not any(pcm.data),
                "size": len(pcm.data),
            }
        else:
            value = json.loads(frame["text"])
        self.history.append(value)
        return value

    async def audio(self, turn, sequence, voiced=True):
        data = struct.pack("<h", 4000 if voiced else 0) * 960
        await self.incoming.put(
            {
                "type": "websocket.receive",
                "bytes": pack_pcm(PCMFrame(UUID(turn), sequence, sequence * 60, data)),
            }
        )


@pytest.fixture
async def app(tmp_path):
    app = create_app(Settings(data_dir=tmp_path, provider=ProviderSettings(mock_delay_s=0.02)))
    async with app.router.lifespan_context(app):
        yield app


@asynccontextmanager
async def audio_connected(app, auto_ack=True):
    socket = AudioSocket(app, auto_ack)
    socket.ticket = (await get_ticket(app, "voice-fixture")).json()
    await socket.open()
    await socket.send({"type": "hello", **socket.ticket, "audio_envelope": "mochi-pcm-v1"})
    await socket.until("hello")
    await socket.until("device_snapshot")
    try:
        yield socket
    finally:
        await socket.close()


async def start_recording(socket, turn):
    await socket.send(
        socket.event(
            "voice_input",
            {
                "state": "start",
                "codec": "pcm_s16le",
                "sample_rate": 16000,
                "source": "fixture",
            },
            turn,
        )
    )
    await socket.until("audio_input_status", lambda m: m["payload"]["state"] == "listening")


async def test_voice_vad_asr_agent_sentence_tts_and_pcm_roundtrip(app):
    async with audio_connected(app) as socket:
        turn = str(uuid4())
        await start_recording(socket, turn)
        for seq in range(2):
            await socket.audio(turn, seq)
        await socket.send(
            socket.event("voice_input", {"state": "stop", "codec": "pcm_s16le"}, turn)
        )
        transcript = await socket.until("transcript")
        assert transcript["payload"]["source"] == "mock"
        assert transcript["turn_id"] == turn
        plan = await socket.until("behavior_plan")
        assert plan["turn_id"] == turn and plan["payload"]["source"] == "mock"
        frames = [m for m in socket.history if m["type"] == "pcm"]
        assert len(frames) == 6 and all(m["silent"] and m["turn_id"] == turn for m in frames)
        assert [m["sequence"] for m in frames] == list(range(6))
        assert any(m["type"] == "text_delta" for m in socket.history)
        assert any(
            m["type"] == "device_snapshot" and m["payload"]["state"] == "SPEAKING"
            for m in socket.history
        )
        session = next(iter(app.state.hub.sessions.values()))
        assert [r.service for r in session.providers.policy.records].count("tts") == 2
        assert len(session.agent.history) == 2


async def test_silence_does_not_call_asr(app):
    async with audio_connected(app) as socket:
        turn = str(uuid4())
        await start_recording(socket, turn)
        await socket.audio(turn, 0, voiced=False)
        await socket.send(
            socket.event("voice_input", {"state": "stop", "codec": "pcm_s16le"}, turn)
        )
        error = await socket.until("error")
        assert error["payload"]["code"] == "no_speech"
        assert next(iter(app.state.hub.sessions.values())).providers.policy.total_calls == 0


async def test_vad_silence_endpoint_without_client_stop(app):
    async with audio_connected(app) as socket:
        turn = str(uuid4())
        await start_recording(socket, turn)
        for seq in range(12):
            await socket.audio(turn, seq, voiced=seq < 2)
        status = await socket.until(
            "audio_input_status", lambda m: m["payload"]["state"] == "ended"
        )
        assert status["payload"]["reason"] == "silence"
        await socket.until("behavior_plan")


async def test_playback_interrupt_cancels_old_audio_and_old_turn_not_committed(app):
    async with audio_connected(app, auto_ack=False) as socket:
        old, new = str(uuid4()), str(uuid4())
        await socket.send(socket.event("text_input", {"text": "你好", "speak": True}, old))
        await socket.until("pcm")
        await socket.send(socket.event("interrupt", {"reason": "user"}, old))
        await socket.until("cancel")
        index = len(socket.history)
        await socket.send(socket.event("text_input", {"text": "新的对话"}, new))
        plan = await socket.until("behavior_plan")
        assert plan["turn_id"] == new
        assert not any(m["type"] == "pcm" and m["turn_id"] == old for m in socket.history[index:])
        assert len(next(iter(app.state.hub.sessions.values())).agent.history) == 2


async def test_late_input_frames_cannot_contaminate_new_capture(app):
    async with audio_connected(app) as socket:
        old, new = str(uuid4()), str(uuid4())
        await start_recording(socket, old)
        await start_recording(socket, new)
        await socket.audio(old, 19)
        await socket.audio(new, 0)
        await socket.audio(new, 1)
        await socket.send(socket.event("voice_input", {"state": "stop", "codec": "pcm_s16le"}, new))
        assert (await socket.until("transcript"))["turn_id"] == new
        assert (await socket.until("behavior_plan"))["turn_id"] == new


async def test_tts_failure_keeps_full_text_response(app):
    async with audio_connected(app) as socket:

        class BrokenTTS:
            async def stream(self, request):
                raise ProviderError("fixture failure")
                yield

        session = next(iter(app.state.hub.sessions.values()))
        session.providers.tts = BrokenTTS()
        await socket.send(socket.event("text_input", {"text": "你好", "speak": True}, str(uuid4())))
        assert (await socket.until("error"))["payload"]["code"] == "tts_unavailable"
        plan = await socket.until("behavior_plan")
        assert plan["payload"]["text"].endswith("固定回复。")


async def test_missing_final_playback_ack_keeps_completed_text(app, monkeypatch):
    from app.speech.output import AudioOutput

    async def no_ack(self):
        raise TimeoutError

    monkeypatch.setattr(AudioOutput, "finish", no_ack)
    async with audio_connected(app) as socket:
        await socket.send(socket.event("text_input", {"text": "你好", "speak": True}, str(uuid4())))
        assert (await socket.until("error"))["payload"]["code"] == "tts_unavailable"
        plan = await socket.until("behavior_plan")
        assert plan["payload"]["text"].endswith("固定回复。")


async def test_asr_failure_degrades_to_text_without_llm_call(app):
    async with audio_connected(app) as socket:

        class BrokenASR:
            async def transcribe(self, audio, request):
                raise ProviderError("secret fixture failure")

        session = next(iter(app.state.hub.sessions.values()))
        session.providers.asr = BrokenASR()
        turn = str(uuid4())
        await start_recording(socket, turn)
        await socket.audio(turn, 0)
        await socket.audio(turn, 1)
        await socket.send(
            socket.event("voice_input", {"state": "stop", "codec": "pcm_s16le"}, turn)
        )
        error = await socket.until("error")
        assert error["payload"]["code"] == "asr_unavailable" and "secret" not in str(error)
        assert session.providers.policy.total_calls == 1
