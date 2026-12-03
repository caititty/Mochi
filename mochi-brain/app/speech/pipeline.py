import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import aclosing

from app.agent.harness import AgentChunk
from app.providers.base import AudioChunk, TTSRequest
from app.providers.registry import Providers
from app.speech.pcm import SentenceSplitter


async def run_pipeline(
    source: AsyncIterator[AgentChunk],
    providers: Providers,
    on_text: Callable[[AgentChunk], Awaitable[AgentChunk | None]],
    on_audio: Callable[[AudioChunk], Awaitable[None]] | None = None,
    on_audio_error: Callable[[], Awaitable[None]] | None = None,
    voice_style: str = "neutral",
):
    """Generate and synthesize concurrently, with at most four queued sentences.

    TaskGroup propagates cancellation/failure to both producer and consumer.
    on_audio owns transport/playback backpressure, never an unbounded buffer.
    """
    sentences: asyncio.Queue[str | None] = asyncio.Queue(4)

    async def produce():
        splitter = SentenceSplitter()
        async with aclosing(source):
            async for chunk in source:
                transformed = await on_text(chunk)
                if transformed is not None:
                    chunk = transformed
                if on_audio:
                    for sentence in splitter.feed(chunk.text):
                        await sentences.put(sentence)
        if on_audio:
            for sentence in splitter.finish():
                await sentences.put(sentence)
            await sentences.put(None)

    async def synthesize():
        failed = False
        while (sentence := await sentences.get()) is not None:
            if failed:
                continue
            # Capability mapping: neutral is the supported common denominator.
            capabilities = getattr(providers.tts, "capabilities", None)
            styles = capabilities.styles if capabilities else ("neutral",)
            style = voice_style if voice_style in styles else "neutral"
            request = TTSRequest(text=sentence, style=style)
            try:
                async with aclosing(providers.tts_stream(request)) as stream:
                    async for chunk in stream:
                        if chunk.data:
                            await on_audio(chunk)
            except Exception:
                if not on_audio_error:
                    raise
                failed = True
                await on_audio_error()
        return failed

    async with asyncio.TaskGroup() as group:
        group.create_task(produce())
        speech = group.create_task(synthesize()) if on_audio else None
    return speech.result() if speech else False
