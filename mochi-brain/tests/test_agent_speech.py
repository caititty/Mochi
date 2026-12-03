import asyncio
import struct
from uuid import uuid4

import pytest

from app.agent.harness import AgentChunk, AgentHarness, AgentInput, Intent, route
from app.config import ProviderSettings
from app.gateway.frames import PCMInput
from app.gateway.messages import UpVoice
from app.providers.base import AudioChunk
from app.providers.policy import ProviderError
from app.providers.registry import create_mock_providers
from app.speech.capture import VoiceCapture
from app.speech.output import AudioOutput
from app.speech.pcm import EnergyVAD, PCMFrame, SentenceSplitter, pack_pcm, unpack_pcm
from app.speech.pipeline import run_pipeline
from app.tools.registry import default_tools


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("你好", Intent.COMPANION),
        ("为什么天空是蓝色？", Intent.KNOWLEDGE),
        ("知识库：解释我的文档", Intent.PRIVATE_KNOWLEDGE),
        ("你还记得我的喜好吗", Intent.MEMORY),
        ("天气怎么样", Intent.REALTIME),
        ("现在几点", Intent.REALTIME),
        ("摇摇尾巴", Intent.ACTION),
        ("请点头一下", Intent.ACTION),
        ("为什么小狗会摇尾巴", Intent.KNOWLEDGE),
        ("解释时间复杂度", Intent.KNOWLEDGE),
        ("明天提醒我学习", Intent.REMINDER),
    ],
)
def test_route_is_explicit_and_knowledge_questions_do_not_move_motors(text, intent):
    assert route(text) == intent


async def test_local_routes_do_not_call_llm_and_do_not_fake_capabilities():
    p = create_mock_providers(ProviderSettings())
    agent = AgentHarness(p)
    for text, expected in [
        ("知识库：论文", "尚未"),
        ("记忆：昨天", "长期记忆尚未"),
        ("提醒我学习", "没有创建"),
        ("天气", "尚未配置"),
        ("现在几点", "北京时间"),
    ]:
        result = [c async for c in agent.stream(AgentInput(text=text))]
        assert expected in "".join(c.text for c in result)
    action = [c async for c in agent.stream(AgentInput(text="摇摇尾巴"))]
    assert action[-1].action.name == "wag_tail"
    assert p.policy.total_calls == 0


async def test_context_is_bounded_and_success_must_be_explicitly_committed():
    agent = AgentHarness(create_mock_providers(ProviderSettings()), context_chars=1000)
    for _ in range(10):
        agent.commit("u" * 100, "a" * 100)
    assert len(agent.history) == 12
    messages = agent.context("hello")
    assert sum(len(m.content) for m in messages) <= 1000
    before = list(agent.history)
    _ = [c async for c in agent.stream(AgentInput(text="你好"))]
    assert list(agent.history) == before
    with pytest.raises(ValueError):
        agent.context("x" * 1000)


async def test_pipeline_cancel_closes_inflight_tts_and_text_source():
    providers = create_mock_providers(ProviderSettings())
    entered, tts_closed, text_closed = asyncio.Event(), asyncio.Event(), asyncio.Event()

    class BlockingTTS:
        async def stream(self, request):
            try:
                entered.set()
                await asyncio.Event().wait()
                yield
            finally:
                tts_closed.set()

    providers.tts = BlockingTTS()

    async def source():
        try:
            yield AgentChunk(text="第一句。")
            await asyncio.Event().wait()
        finally:
            text_closed.set()

    async def sink(_):
        pass

    task = asyncio.create_task(run_pipeline(source(), providers, sink, sink))
    await asyncio.wait_for(entered.wait(), 1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert tts_closed.is_set() and text_closed.is_set()
    assert providers.policy.records[-1].status == "cancelled"


async def test_tool_schema_and_permissions_reject_gpio_and_unconfirmed_external_actions():
    registry = default_tools()
    for name, params, permissions in [
        ("pet_behavior", {"name": "gpio", "pwm": 255}, {"behavior"}),
        ("pet_behavior", {"name": "nod"}, {"read"}),
        ("set_reminder", {"query": "tomorrow"}, {"read"}),
        ("unknown", {}, {"read"}),
    ]:
        with pytest.raises(ValueError):
            await registry.call(name, params, permissions)


def test_pcm_frame_identity_and_boundary_checks():
    frame = PCMFrame(uuid4(), 7, 420, b"\x00\x10" * 960)
    packed = pack_pcm(frame)
    assert len(packed) == 1956 and unpack_pcm(packed) == frame
    assert packed[:8] == b"MCHI\x01\x01\x00\x00"
    for malformed in (packed[:-1], b"bad", packed[:4] + b"\x02" + packed[5:]):
        with pytest.raises(ValueError):
            unpack_pcm(malformed)
    with pytest.raises(ValueError):
        pack_pcm(PCMFrame(uuid4(), 0, 0, b"odd"))


def test_vad_requires_voiced_input_and_endpoints_after_silence():
    vad = EnergyVAD()
    silence = b"\x00\x00" * 960
    tone = struct.pack("<h", 4000) * 960
    assert not vad.feed(tone) and not vad.has_speech
    assert not vad.feed(tone) and vad.has_speech
    for _ in range(9):
        assert not vad.feed(silence)
    assert vad.feed(silence)
    assert not EnergyVAD().feed(silence)


def test_capture_rejects_reordered_input():
    event = UpVoice(
        type="voice_input",
        device_id="test",
        session_id=uuid4(),
        turn_id=uuid4(),
        payload={"state": "start", "codec": "pcm_s16le"},
    )
    capture = VoiceCapture(event)
    with pytest.raises(ValueError):
        capture.feed(PCMInput(sequence=1, timestamp_ms=60, data=b"\x00\x00" * 960))
    assert not capture.pcm


def test_splitter_handles_cross_chunk_punctuation_and_length():
    splitter = SentenceSplitter(max_chars=6)
    assert splitter.feed("你好") == []
    assert splitter.feed("呀。第二") == ["你好呀。"]
    assert splitter.feed("句话123") == ["第二句话12"]
    assert splitter.finish() == ["3"]


async def test_llm_and_sentence_tts_run_concurrently():
    providers = create_mock_providers(ProviderSettings())
    audio_started = asyncio.Event()

    async def source():
        yield AgentChunk(text="第一句。", simulated=True)
        await audio_started.wait()  # Deadlocks if synthesis waits for full LLM completion.
        yield AgentChunk(text="第二句。", simulated=True)

    text = []

    async def on_text(chunk):
        text.append(chunk.text)

    async def on_audio(chunk):
        audio_started.set()

    await asyncio.wait_for(run_pipeline(source(), providers, on_text, on_audio), 1)
    assert text == ["第一句。", "第二句。"] and providers.policy.total_calls == 2


async def test_tts_failure_drains_sentence_queue_and_finishes_text_fallback():
    providers = create_mock_providers(ProviderSettings())

    class BrokenTTS:
        async def stream(self, request):
            raise ProviderError("fixture")
            yield

    providers.tts = BrokenTTS()
    text, failed = [], []

    async def source():
        for _ in range(10):
            yield AgentChunk(text="一句。")

    async def on_text(chunk):
        text.append(chunk.text)

    async def on_audio(_):
        pass

    async def on_error():
        failed.append(True)

    assert await asyncio.wait_for(run_pipeline(source(), providers, on_text, on_audio, on_error), 1)
    assert len(text) == 10 and failed == [True]


@pytest.mark.parametrize("sample_rate", [16000, 48000])
async def test_playback_window_is_bounded_and_acks_cannot_inflate_credits(sample_rate):
    sent, eighth, ninth = [], asyncio.Event(), asyncio.Event()

    async def send(data):
        sent.append(unpack_pcm(data))
        if len(sent) == 8:
            eighth.set()
        if len(sent) == 9:
            ninth.set()

    output = AudioOutput(uuid4(), send)
    task = asyncio.create_task(
        output.push(
            AudioChunk(
                data=b"\x00\x00" * min(3200, sample_rate // 10) * 9,
                codec="pcm_s16le",
                sample_rate=sample_rate,
                simulated=True,
            )
        )
    )
    await asyncio.wait_for(eighth.wait(), 1)
    assert len(sent) == 8 and not task.done()
    assert not output.acknowledge(99)
    assert output.acknowledge(0) and not output.acknowledge(0)
    await asyncio.wait_for(ninth.wait(), 1)
    for sequence in range(1, 9):
        assert output.acknowledge(sequence)
    await task
    await output.finish()
    assert not output.pending
