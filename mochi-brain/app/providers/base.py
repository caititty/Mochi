from collections.abc import AsyncIterator
from typing import Literal, Protocol

from pydantic import Field

from app.gateway.messages import StrictModel


class Usage(StrictModel):
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    audio_ms: int = Field(default=0, ge=0)
    estimated: bool = False


class Message(StrictModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str


class ToolSpec(StrictModel):
    name: str
    description: str
    parameters: dict


class ToolCall(StrictModel):
    id: str
    name: str
    arguments: dict


class LLMRequest(StrictModel):
    messages: list[Message] = Field(min_length=1)
    tools: list[ToolSpec] = Field(default_factory=list)
    response_schema: dict | None = None
    max_output_tokens: int = Field(default=256, ge=1, le=8192)


class TextChunk(StrictModel):
    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    final: bool = False
    usage: Usage | None = None
    simulated: bool


class ASRRequest(StrictModel):
    codec: Literal["opus", "pcm_s16le"] = "pcm_s16le"
    sample_rate: Literal[16000, 24000, 48000] = 16000
    language: str = "zh"


class Transcript(StrictModel):
    text: str
    simulated: bool
    usage: Usage = Field(default_factory=Usage)


class TTSRequest(StrictModel):
    text: str = Field(min_length=1, max_length=4000)
    style: str = "neutral"


class TTSCapabilities(StrictModel):
    styles: tuple[str, ...] = ("neutral",)
    codecs: tuple[str, ...] = ("pcm_s16le",)


class AudioChunk(StrictModel):
    data: bytes
    codec: Literal["opus", "pcm_s16le"]
    sample_rate: Literal[16000, 24000, 48000]
    final: bool = False
    usage: Usage | None = None
    simulated: bool


class Embeddings(StrictModel):
    vectors: list[list[float]]
    model_id: str
    simulated: bool


class RankedItem(StrictModel):
    index: int = Field(ge=0)
    score: float


class Ranking(StrictModel):
    items: list[RankedItem]
    simulated: bool


class SearchHit(StrictModel):
    title: str
    url: str
    snippet: str


class SearchResults(StrictModel):
    hits: list[SearchHit]
    simulated: bool


class ASRProvider(Protocol):
    async def transcribe(self, audio: AsyncIterator[bytes], request: ASRRequest) -> Transcript: ...


class LLMProvider(Protocol):
    def stream(self, request: LLMRequest) -> AsyncIterator[TextChunk]: ...


class TTSProvider(Protocol):
    capabilities: TTSCapabilities

    def stream(self, request: TTSRequest) -> AsyncIterator[AudioChunk]: ...


class EmbeddingProvider(Protocol):
    async def embed(self, texts: list[str]) -> Embeddings: ...


class RerankProvider(Protocol):
    async def rerank(self, query: str, documents: list[str]) -> Ranking: ...


class SearchProvider(Protocol):
    async def search(self, query: str, limit: int = 5) -> SearchResults: ...
