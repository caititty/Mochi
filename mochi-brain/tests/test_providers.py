import asyncio
from contextlib import aclosing

import pytest

from app.config import ProviderSettings
from app.observability import trace_scope
from app.providers.base import ASRRequest, LLMRequest, Message, TTSRequest
from app.providers.policy import ProviderError, ProviderPolicy, ProviderTimeout, ProviderUnavailable
from app.providers.registry import create_mock_providers


async def audio_fixture():
    yield b"\x00\x00" * 1600


async def test_six_mock_providers_are_explicitly_simulated():
    p = create_mock_providers(ProviderSettings())
    transcript = await p.transcribe(audio_fixture(), ASRRequest())
    assert transcript.simulated and transcript.text.startswith("[Mock ASR]")
    assert transcript.usage.audio_ms == 100
    with trace_scope("provider-fixture"):
        chunks = [
            c
            async for c in p.llm_stream(
                LLMRequest(messages=[Message(role="user", content="fixture")])
            )
        ]
    assert all(c.simulated for c in chunks)
    assert chunks[-1].final and chunks[-1].usage.estimated
    assert p.policy.records[-1].trace_id == "provider-fixture"
    audio = [c async for c in p.tts_stream(TTSRequest(text="test"))]
    assert all(c.simulated and set(c.data) == {0} for c in audio)
    assert sum(len(c.data) for c in audio) == 9600  # Exactly 300 ms mono s16le at 16 kHz.
    assert audio[-1].usage.audio_ms == 300
    vectors = await p.embed(["麻薯", "麻薯", ""])
    assert vectors.simulated and vectors.vectors[0] == vectors.vectors[1]
    assert vectors.vectors[2] == [0.0] * 16
    rank = await p.rerank("麻薯", ["天气", "麻薯"])
    assert rank.simulated and rank.items[0].index == 1
    search = await p.search("today weather")
    assert search.simulated and search.hits[0].url.endswith(".invalid/mock")
    assert p.policy.total_calls == 6
    assert all(r.status == "ok" for r in p.policy.records)


async def test_mock_tts_rejects_unsupported_style():
    p = create_mock_providers(ProviderSettings())
    with pytest.raises(ProviderError):
        _ = [c async for c in p.tts_stream(TTSRequest(text="test", style="cheerful"))]


async def test_retry_transient_unary_failure():
    policy = ProviderPolicy(ProviderSettings(retry_delay_s=0))
    count = 0

    async def operation():
        nonlocal count
        count += 1
        if count == 1:
            raise ProviderUnavailable("test")
        return "ok"

    assert await policy.call("fixture", operation) == "ok"
    assert count == policy.records[-1].attempts == 2


async def test_stream_retry_before_first_chunk_only():
    policy = ProviderPolicy(ProviderSettings(retry_delay_s=0))
    attempts = 0

    async def source():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ProviderUnavailable("test")
        yield "once"

    assert [c async for c in policy.stream("fixture", source)] == ["once"]
    assert attempts == 2


async def test_partial_stream_never_retried_or_duplicated():
    policy = ProviderPolicy(ProviderSettings(retry_delay_s=0))
    received = []

    async def source():
        yield "partial"
        raise ProviderUnavailable("test")

    with pytest.raises(ProviderUnavailable):
        async for chunk in policy.stream("fixture", source):
            received.append(chunk)
    assert received == ["partial"] and policy.records[-1].attempts == 1


@pytest.mark.parametrize("streaming", [False, True])
async def test_total_deadline(streaming):
    policy = ProviderPolicy(ProviderSettings(timeout_s=0.01))

    async def unary():
        await asyncio.Event().wait()

    async def stream():
        await unary()
        yield "unreachable"

    with pytest.raises(ProviderTimeout):
        if streaming:
            _ = [chunk async for chunk in policy.stream("fixture", stream)]
        else:
            await policy.call("fixture", unary)
    assert policy.records[-1].status == "timeout"


async def test_stream_cancellation_closes_source():
    policy = ProviderPolicy(ProviderSettings())
    entered, closed = asyncio.Event(), asyncio.Event()

    async def source():
        try:
            entered.set()
            await asyncio.Event().wait()
            yield "unreachable"
        finally:
            closed.set()

    async def consume():
        return [chunk async for chunk in policy.stream("fixture", source)]

    task = asyncio.create_task(consume())
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert closed.is_set() and policy.records[-1].status == "cancelled"


async def test_early_consumer_exit_closes_generator():
    policy = ProviderPolicy(ProviderSettings())
    closed = []

    async def source():
        try:
            yield "first"
            yield "second"
        finally:
            closed.append(True)

    async with aclosing(policy.stream("fixture", source)) as stream:
        assert await anext(stream) == "first"
    assert closed == [True] and policy.records[-1].status == "cancelled"


async def test_suspended_stream_deadline_does_not_cancel_consumer_work():
    policy = ProviderPolicy(ProviderSettings(timeout_s=0.005))

    async def source():
        yield "first"
        yield "second"

    async with aclosing(policy.stream("fixture", source)) as stream:
        assert await anext(stream) == "first"
        await asyncio.sleep(0.015)  # Consumer work survives an expired provider deadline.
        with pytest.raises(ProviderTimeout):
            await anext(stream)


async def test_generic_errors_not_retried_and_asr_input_not_replayed():
    policy = ProviderPolicy(ProviderSettings(retry_delay_s=0))

    async def broken():
        raise ValueError("permanent")

    with pytest.raises(ValueError):
        await policy.call("fixture", broken)
    assert policy.records[-1].attempts == 1

    p = create_mock_providers(ProviderSettings())

    class BrokenASR:
        async def transcribe(self, audio, request):
            async for _ in audio:
                pass
            raise ProviderUnavailable("consumed")

    p.asr = BrokenASR()
    with pytest.raises(ProviderUnavailable):
        await p.transcribe(audio_fixture(), ASRRequest())
    assert p.policy.records[-1].attempts == 1
