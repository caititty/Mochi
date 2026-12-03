"""Opt-in OpenAI-compatible HTTP contracts, configurable independently per service.

No SDK dependency, fixed vendor, implicit credentials or external calls in tests.
The provider must implement Chat Completions SSE / WAV transcription / raw PCM speech.
"""

import io
import json
import os
import wave
from collections.abc import AsyncIterator, Mapping
from urllib.parse import urlsplit

import httpx
from pydantic import Field, SecretStr

from app.gateway.messages import StrictModel
from app.providers.base import (
    ASRRequest,
    AudioChunk,
    Embeddings,
    LLMRequest,
    Ranking,
    SearchResults,
    TextChunk,
    ToolCall,
    Transcript,
    TTSCapabilities,
    TTSRequest,
    Usage,
)
from app.providers.policy import ProviderError, ProviderUnavailable


class Endpoint(StrictModel):
    url: str
    model: str
    key: SecretStr = Field(default=SecretStr(""), exclude=True, repr=False)
    voice: str = ""


def endpoints_from_env(
    env: Mapping[str, str] | None = None, *, services=("LLM", "ASR", "TTS")
) -> dict[str, Endpoint]:
    env = os.environ if env is None else env
    endpoints = {}
    for name in services:
        url, model = env.get(f"MOCHI_{name}_URL", ""), env.get(f"MOCHI_{name}_MODEL", "")
        parts = urlsplit(url)
        if (
            not model
            or not parts.hostname
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
        ):
            raise ValueError(f"MOCHI_{name}_URL and MODEL must be configured explicitly")
        if parts.scheme != "https" and not (
            parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1", "::1"}
        ):
            raise ValueError("HTTP providers require HTTPS or loopback HTTP")
        endpoints[name.lower()] = Endpoint(
            url=url,
            model=model,
            key=SecretStr(env.get(f"MOCHI_{name}_API_KEY", "")),
            voice=env.get("MOCHI_TTS_VOICE", "") if name == "TTS" else "",
        )
    if "tts" in endpoints and not endpoints["tts"].voice:
        raise ValueError("MOCHI_TTS_VOICE must be configured explicitly")
    return endpoints


class HTTPBase:
    is_remote = True

    def __init__(self, endpoint: Endpoint, transport: httpx.AsyncBaseTransport | None = None):
        self.endpoint, self.transport = endpoint, transport

    def client(self):
        key = self.endpoint.key.get_secret_value()
        return httpx.AsyncClient(
            headers={"Authorization": f"Bearer {key}"} if key else {},
            timeout=30,
            transport=self.transport,
            trust_env=False,
            follow_redirects=False,
        )

    def check(self, response: httpx.Response):
        if response.status_code == 429 or response.status_code >= 500:
            raise ProviderUnavailable("HTTP provider temporarily unavailable")
        if not 200 <= response.status_code < 300:
            raise ProviderError("HTTP provider rejected request")

    async def json_post(self, payload: dict):
        try:
            async with self.client() as client:
                async with client.stream("POST", self.endpoint.url, json=payload) as response:
                    self.check(response)
                    content = bytearray()
                    async for part in response.aiter_bytes():
                        content.extend(part)
                        if len(content) > 16 * 1024 * 1024:
                            raise ProviderError("Provider response exceeds budget")
                    return json.loads(content)
        except httpx.TransportError:
            raise ProviderUnavailable("Provider transport unavailable") from None
        except (ValueError, TypeError):
            raise ProviderError("Invalid provider JSON") from None


def optional_endpoints_from_env(
    env: Mapping[str, str] | None = None,
    *,
    services=("EMBEDDING", "RERANK", "SEARCH"),
    required=False,
):
    env = os.environ if env is None else env
    result = {}
    for name in services:
        url, model = env.get(f"MOCHI_{name}_URL", ""), env.get(f"MOCHI_{name}_MODEL", "")
        if not url and not model and not required:
            continue
        parsed = urlsplit(url)
        if (
            not model
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(f"MOCHI_{name}_URL and MODEL must be configured explicitly")
        if parsed.scheme != "https" and not (
            parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        ):
            raise ValueError("Providers require HTTPS or loopback HTTP")
        result[name.lower()] = Endpoint(
            url=url, model=model, key=SecretStr(env.get(f"MOCHI_{name}_API_KEY", ""))
        )
    return result


def configured_endpoints(settings, env=None):
    """Resolve only explicitly enabled services; http retains its original full-voice contract."""
    if settings.mode == "mock":
        return {}
    services = ["LLM", "ASR", "TTS"] if settings.mode == "http" else ["LLM"]
    for name in settings.additional_http_services:
        if name in {"asr", "tts"} and name.upper() not in services:
            services.append(name.upper())
    result = endpoints_from_env(env, services=tuple(services))
    if settings.mode == "http":
        result.update(optional_endpoints_from_env(env))
    selected = tuple(
        name.upper()
        for name in settings.additional_http_services
        if name in {"embedding", "rerank", "search"}
    )
    result.update(optional_endpoints_from_env(env, services=selected, required=True))
    return result


class HTTPEmbedding(HTTPBase):
    async def embed(self, texts: list[str]) -> Embeddings:
        from app.rag.index import checked_matrix

        if not texts or len(texts) > 500 or sum(map(len, texts)) > 500000:
            raise ProviderError("Embedding input budget exceeded")
        result = await self.json_post({"model": self.endpoint.model, "input": texts})
        try:
            data = result["data"]
            if not isinstance(data, list) or len(data) != len(texts):
                raise ValueError
            indices = [item["index"] for item in data]
            if sorted(indices) != list(range(len(texts))):
                raise ValueError
            vectors = [item["embedding"] for item in sorted(data, key=lambda item: item["index"])]
            checked_matrix(vectors)
            if result.get("model", self.endpoint.model) != self.endpoint.model:
                raise ValueError
            return Embeddings(vectors=vectors, model_id=self.endpoint.model, simulated=False)
        except (KeyError, TypeError, ValueError):
            raise ProviderError("Invalid embedding response") from None


class HTTPRerank(HTTPBase):
    async def rerank(self, query: str, documents: list[str]) -> Ranking:
        result = await self.json_post(
            {"model": self.endpoint.model, "query": query, "documents": documents}
        )
        try:
            ranking = Ranking.model_validate({"items": result["items"], "simulated": False})
            indices = [item.index for item in ranking.items]
            import math

            if (
                len(indices) != len(set(indices))
                or any(i >= len(documents) for i in indices)
                or any(not math.isfinite(item.score) for item in ranking.items)
            ):
                raise ValueError
            return ranking
        except (KeyError, TypeError, ValueError):
            raise ProviderError("Invalid rerank response") from None


class HTTPSearch(HTTPBase):
    async def search(self, query: str, limit=5) -> SearchResults:
        result = await self.json_post(
            {"model": self.endpoint.model, "query": query, "limit": limit}
        )
        try:
            results = SearchResults.model_validate({"hits": result["hits"], "simulated": False})
            if len(results.hits) > limit or any(
                urlsplit(hit.url).scheme not in {"https", "http"}
                or len(hit.snippet) > 600
                or len(hit.title) > 200
                for hit in results.hits
            ):
                raise ValueError
            return results
        except (KeyError, TypeError, ValueError):
            raise ProviderError("Invalid search response") from None


class HTTPLLM(HTTPBase):
    async def stream(self, request: LLMRequest) -> AsyncIterator[TextChunk]:
        payload = {
            "model": self.endpoint.model,
            "messages": [m.model_dump() for m in request.messages],
            "stream": True,
            "max_tokens": request.max_output_tokens,
            "stream_options": {"include_usage": True},
        }
        if request.tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    },
                }
                for t in request.tools
            ]
        if request.response_schema:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "mochi_response",
                    "strict": True,
                    "schema": request.response_schema,
                },
            }
        calls, usage, done, size = {}, None, False, 0
        try:
            async with self.client() as client:
                async with client.stream("POST", self.endpoint.url, json=payload) as response:
                    self.check(response)
                    async for line in response.aiter_lines():
                        size += len(line)
                        if size > 500_000:
                            raise ProviderError("LLM event budget exceeded")
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            done = True
                            break
                        part = json.loads(data)
                        if part.get("usage"):
                            u = part["usage"]
                            usage = Usage(
                                input_tokens=u.get("prompt_tokens", 0),
                                output_tokens=u.get("completion_tokens", 0),
                            )
                        for choice in part.get("choices", [])[:1]:
                            delta = choice.get("delta", {})
                            if delta.get("content"):
                                yield TextChunk(text=delta["content"], simulated=False)
                            for call in delta.get("tool_calls", []):
                                index = call.get("index", 0)
                                if index not in calls:
                                    if len(calls) >= 4:
                                        raise ProviderError("Too many tool calls")
                                    calls[index] = {"id": "", "name": "", "arguments": ""}
                                dest = calls[index]
                                if call.get("id"):
                                    dest["id"] = call["id"]
                                function = call.get("function", {})
                                dest["name"] += function.get("name", "")
                                dest["arguments"] += function.get("arguments", "")
                    if not done:
                        raise ProviderError("Incomplete LLM stream")
            tools = [
                ToolCall(id=c["id"], name=c["name"], arguments=json.loads(c["arguments"]))
                for c in calls.values()
            ]
            yield TextChunk(final=True, tool_calls=tools, usage=usage, simulated=False)
        except httpx.TransportError:
            raise ProviderUnavailable("LLM transport unavailable") from None
        except (ValueError, KeyError, TypeError):
            raise ProviderError("Invalid LLM response") from None


class HTTPASR(HTTPBase):
    async def transcribe(self, audio: AsyncIterator[bytes], request: ASRRequest) -> Transcript:
        if request.codec != "pcm_s16le":
            raise ProviderError("HTTP ASR adapter requires PCM input")
        pcm = bytearray()
        async for chunk in audio:
            pcm.extend(chunk)
            if len(pcm) > 1_000_000:
                raise ProviderError("ASR audio budget exceeded")
        if not pcm or len(pcm) % 2:
            raise ProviderError("Invalid ASR PCM")
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(request.sample_rate)
            wav.writeframes(pcm)
        try:
            async with self.client() as client:
                response = await client.post(
                    self.endpoint.url,
                    data={"model": self.endpoint.model, "language": request.language},
                    files={"file": ("turn.wav", buffer.getvalue(), "audio/wav")},
                )
                self.check(response)
                text = response.json()["text"]
                if not isinstance(text, str) or len(text) > 4000:
                    raise ValueError
                return Transcript(
                    text=text,
                    simulated=False,
                    usage=Usage(audio_ms=len(pcm) * 1000 // (request.sample_rate * 2)),
                )
        except httpx.TransportError:
            raise ProviderUnavailable("ASR transport unavailable") from None
        except (ValueError, KeyError, TypeError):
            raise ProviderError("Invalid ASR response") from None


class HTTPTTS(HTTPBase):
    capabilities = TTSCapabilities(styles=("neutral",))

    async def stream(self, request: TTSRequest) -> AsyncIterator[AudioChunk]:
        if request.style != "neutral":
            raise ProviderError("Unsupported HTTP TTS style")
        total, pending = 0, b""
        try:
            async with self.client() as client:
                async with client.stream(
                    "POST",
                    self.endpoint.url,
                    json={
                        "model": self.endpoint.model,
                        "input": request.text,
                        "voice": self.endpoint.voice,
                        "response_format": "pcm",
                    },
                ) as response:
                    self.check(response)
                    content_type = response.headers.get("content-type", "").split(";")[0]
                    if content_type not in {"application/octet-stream", "audio/pcm"}:
                        raise ProviderError("TTS endpoint must return raw PCM")
                    async for data in response.aiter_bytes(4800):
                        total += len(data)
                        if total > 1_440_000:
                            raise ProviderError("TTS audio budget exceeded")
                        pending += data
                        whole = len(pending) // 2 * 2
                        if whole:
                            yield AudioChunk(
                                data=pending[:whole],
                                codec="pcm_s16le",
                                sample_rate=24000,
                                simulated=False,
                            )
                            pending = pending[whole:]
            if pending or not total:
                raise ProviderError("Invalid TTS PCM response")
            yield AudioChunk(
                data=b"",
                codec="pcm_s16le",
                sample_rate=24000,
                final=True,
                simulated=False,
                usage=Usage(audio_ms=total * 1000 // 48000),
            )
        except httpx.TransportError:
            raise ProviderUnavailable("TTS transport unavailable") from None
