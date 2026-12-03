"""Injection boundary. No credentials are needed and no vendor is silently selected."""

from collections.abc import AsyncIterator
from dataclasses import dataclass

from app.config import ProviderSettings
from app.providers.base import (
    ASRProvider,
    ASRRequest,
    AudioChunk,
    EmbeddingProvider,
    Embeddings,
    LLMProvider,
    LLMRequest,
    Ranking,
    RerankProvider,
    SearchProvider,
    SearchResults,
    TextChunk,
    Transcript,
    TTSProvider,
    TTSRequest,
)
from app.providers.mock import MockASR, MockEmbedding, MockLLM, MockRerank, MockSearch, MockTTS
from app.providers.policy import ProviderPolicy


@dataclass
class Providers:
    asr: ASRProvider
    llm: LLMProvider
    tts: TTSProvider
    embedding: EmbeddingProvider
    reranker: RerankProvider
    searcher: SearchProvider
    policy: ProviderPolicy

    @property
    def service_modes(self):
        return {
            name: ("http" if getattr(getattr(self, attribute), "is_remote", False) else "mock")
            for name, attribute in (
                ("asr", "asr"),
                ("llm", "llm"),
                ("tts", "tts"),
                ("embedding", "embedding"),
                ("rerank", "reranker"),
                ("search", "searcher"),
            )
        }

    def voice_available(self, direction):
        service = "asr" if direction == "input" else "tts"
        return self.policy.settings.mode == "mock" or self.service_modes[service] == "http"

    async def transcribe(self, audio: AsyncIterator[bytes], request: ASRRequest) -> Transcript:
        # Input streams cannot be replayed safely. Do not retry ASR after consuming input.
        return await self.policy.call(
            "asr", lambda: self.asr.transcribe(audio, request), retry=False
        )

    def llm_stream(self, request: LLMRequest) -> AsyncIterator[TextChunk]:
        return self.policy.stream("llm", lambda: self.llm.stream(request))

    def tts_stream(self, request: TTSRequest) -> AsyncIterator[AudioChunk]:
        return self.policy.stream("tts", lambda: self.tts.stream(request))

    async def embed(self, texts: list[str]) -> Embeddings:
        return await self.policy.call("embedding", lambda: self.embedding.embed(texts))

    async def rerank(self, query: str, documents: list[str]) -> Ranking:
        return await self.policy.call("rerank", lambda: self.reranker.rerank(query, documents))

    async def search(self, query: str, limit: int = 5) -> SearchResults:
        return await self.policy.call("search", lambda: self.searcher.search(query, limit))


def create_mock_providers(settings: ProviderSettings) -> Providers:
    return Providers(
        MockASR(),
        MockLLM(settings.mock_delay_s),
        MockTTS(),
        MockEmbedding(),
        MockRerank(),
        MockSearch(),
        ProviderPolicy(settings),
    )


def create_providers(settings: ProviderSettings) -> Providers:
    providers = create_mock_providers(settings)
    if settings.mode in {"http", "llm"}:
        from app.providers.http import (
            HTTPASR,
            HTTPLLM,
            HTTPTTS,
            HTTPEmbedding,
            HTTPRerank,
            HTTPSearch,
            configured_endpoints,
        )

        endpoints = configured_endpoints(settings)
        adapters = {
            "asr": HTTPASR,
            "llm": HTTPLLM,
            "tts": HTTPTTS,
            "embedding": HTTPEmbedding,
            "rerank": HTTPRerank,
            "search": HTTPSearch,
        }
        attributes = {"rerank": "reranker", "search": "searcher"}
        for name, endpoint in endpoints.items():
            setattr(providers, attributes.get(name, name), adapters[name](endpoint))
    return providers
