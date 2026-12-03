"""Deterministic fixtures, NOT model performance or real ASR/TTS/search results."""

import asyncio
import hashlib
import math
from collections.abc import AsyncIterator

from app.providers.base import (
    ASRRequest,
    AudioChunk,
    Embeddings,
    LLMRequest,
    RankedItem,
    Ranking,
    SearchHit,
    SearchResults,
    TextChunk,
    Transcript,
    TTSCapabilities,
    TTSRequest,
    Usage,
)
from app.providers.policy import ProviderError


class MockASR:
    def __init__(self, transcript: str = "[Mock ASR] 你好，麻薯"):
        self.transcript = transcript

    async def transcribe(self, audio: AsyncIterator[bytes], request: ASRRequest) -> Transcript:
        size = 0
        async for chunk in audio:
            size += len(chunk)
            if size > 1_000_000:
                raise ProviderError("Mock audio fixture exceeds 1 MB")
        # Deliberately do not claim to decode audio or infer duration for Opus.
        duration = size * 1000 // (request.sample_rate * 2) if request.codec == "pcm_s16le" else 0
        return Transcript(
            text=self.transcript, simulated=True, usage=Usage(audio_ms=duration, estimated=True)
        )


class MockLLM:
    def __init__(self, delay_s: float = 0.001):
        self.delay_s = delay_s

    async def stream(self, request: LLMRequest) -> AsyncIterator[TextChunk]:
        reply = "[Mock] 麻薯收到啦。这是用于验证链路的固定回复。"
        # Fixture length, not a real tokenizer or a real vendor token limit.
        reply = reply[: request.max_output_tokens]
        for start in range(0, len(reply), 6):
            await asyncio.sleep(self.delay_s)
            yield TextChunk(text=reply[start : start + 6], simulated=True)
        yield TextChunk(
            final=True,
            simulated=True,
            usage=Usage(
                input_tokens=sum(len(m.content) for m in request.messages),
                output_tokens=len(reply),
                estimated=True,
            ),
        )


class MockTTS:
    capabilities = TTSCapabilities(styles=("neutral",))

    async def stream(self, request: TTSRequest) -> AsyncIterator[AudioChunk]:
        if request.style not in self.capabilities.styles:
            raise ProviderError("Unsupported mock voice style; map to neutral first")
        for index in range(3):
            await asyncio.sleep(0)
            yield AudioChunk(
                data=b"\x00\x00" * 1600,  # 100 ms PCM silence, never claimed to be speech.
                codec="pcm_s16le",
                sample_rate=16000,
                simulated=True,
                final=index == 2,
                usage=Usage(audio_ms=300, estimated=True) if index == 2 else None,
            )


class MockEmbedding:
    async def embed(self, texts: list[str]) -> Embeddings:
        vectors = []
        for text in texts:
            vector = [0.0] * 16
            for character in text:
                digest = hashlib.blake2b(character.encode(), digest_size=2).digest()
                vector[digest[0] % 16] += 1 if digest[1] % 2 else -1
            norm = math.sqrt(sum(x * x for x in vector)) or 1
            vectors.append([x / norm for x in vector])
        return Embeddings(vectors=vectors, model_id="mock-char-hash-16-v1", simulated=True)


class MockRerank:
    async def rerank(self, query: str, documents: list[str]) -> Ranking:
        query_chars = set(query)
        items = [
            RankedItem(index=i, score=len(query_chars & set(doc)) / max(1, len(query_chars)))
            for i, doc in enumerate(documents)
        ]
        return Ranking(items=sorted(items, key=lambda item: -item.score), simulated=True)


class MockSearch:
    async def search(self, query: str, limit: int = 5) -> SearchResults:
        if not 1 <= limit <= 20:
            raise ProviderError("Search limit must be between 1 and 20")
        return SearchResults(
            hits=[
                SearchHit(
                    title="[Mock] 非联网检索结果",
                    url="https://example.invalid/mock",
                    snippet="固定测试数据，不提供天气、新闻或其他实时事实。",
                )
            ],
            simulated=True,
        )
