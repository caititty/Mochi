import json

import httpx
import pytest

from app.providers.base import ASRRequest, LLMRequest, Message, TTSRequest
from app.providers.http import HTTPASR, HTTPLLM, HTTPTTS, Endpoint, endpoints_from_env
from app.providers.policy import ProviderError, ProviderUnavailable


def endpoint():
    return Endpoint(
        url="https://fixture.invalid/endpoint",
        model="fixture-model",
        key="secret-fixture",
        voice="fixture-voice",
    )


async def test_sse_text_tool_fragments_and_vendor_usage():
    def request(req):
        assert req.headers["authorization"] == "Bearer secret-fixture"
        data = json.loads(req.content)
        assert data["model"] == "fixture-model" and data["stream"]
        chunks = [
            {"choices": [{"delta": {"content": "你好"}}]},
            {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "id0",
                                    "function": {"name": "current_time", "arguments": "{"},
                                }
                            ]
                        }
                    }
                ]
            },
            {
                "choices": [
                    {"delta": {"tool_calls": [{"index": 0, "function": {"arguments": "}"}}]}}
                ]
            },
            {"choices": [], "usage": {"prompt_tokens": 8, "completion_tokens": 2}},
        ]
        return httpx.Response(
            200, text="\n\n".join("data: " + json.dumps(c) for c in chunks) + "\n\ndata: [DONE]\n\n"
        )

    provider = HTTPLLM(endpoint(), httpx.MockTransport(request))
    result = [
        c async for c in provider.stream(LLMRequest(messages=[Message(role="user", content="hi")]))
    ]
    assert result[0].text == "你好" and not result[0].simulated
    assert result[-1].tool_calls[0].arguments == {}
    assert result[-1].usage.input_tokens == 8 and not result[-1].usage.estimated


@pytest.mark.parametrize(
    ("status", "error"),
    [(401, ProviderError), (429, ProviderUnavailable), (503, ProviderUnavailable)],
)
async def test_http_errors_are_sanitized(status, error):
    provider = HTTPLLM(
        endpoint(), httpx.MockTransport(lambda _: httpx.Response(status, text="secret vendor body"))
    )
    with pytest.raises(error) as exc:
        _ = [
            c
            async for c in provider.stream(
                LLMRequest(messages=[Message(role="user", content="hi")])
            )
        ]
    assert "secret" not in str(exc.value) and "fixture.invalid" not in str(exc.value)


async def test_incomplete_sse_not_treated_as_complete_answer():
    provider = HTTPLLM(
        endpoint(),
        httpx.MockTransport(
            lambda _: httpx.Response(
                200, text='data: {"choices":[{"delta":{"content":"partial"}}]}\n'
            )
        ),
    )
    chunks = []
    with pytest.raises(ProviderError):
        async for chunk in provider.stream(
            LLMRequest(messages=[Message(role="user", content="hi")])
        ):
            chunks.append(chunk.text)
    assert chunks == ["partial"]


async def test_asr_wraps_pcm_in_memory_wav_and_tts_returns_raw_pcm():
    def transcribe(req):
        assert b"RIFF" in req.content and b"WAVE" in req.content
        assert b"fixture-model" in req.content
        return httpx.Response(200, json={"text": "转写夹具"})

    async def pcm():
        yield b"\x00\x00" * 1600

    result = await HTTPASR(endpoint(), httpx.MockTransport(transcribe)).transcribe(
        pcm(), ASRRequest()
    )
    assert not result.simulated and result.usage.audio_ms == 100

    provider = HTTPTTS(
        endpoint(),
        httpx.MockTransport(
            lambda _: httpx.Response(
                200, content=b"\x00\x10" * 2400, headers={"content-type": "audio/pcm"}
            )
        ),
    )
    chunks = [c async for c in provider.stream(TTSRequest(text="hi"))]
    assert len(chunks[0].data) == 4800 and chunks[0].sample_rate == 24000
    assert chunks[-1].final and chunks[-1].usage.audio_ms == 100


def test_http_configuration_is_explicit_and_secrets_not_serialized():
    with pytest.raises(ValueError):
        endpoints_from_env({})
    env = {
        f"MOCHI_{s}_{key}": value
        for s in ("LLM", "ASR", "TTS")
        for key, value in (
            ("URL", "https://fixture.invalid/endpoint"),
            ("MODEL", "fixture"),
            ("API_KEY", "secret-fixture"),
        )
    }
    env["MOCHI_TTS_VOICE"] = "voice"
    endpoints = endpoints_from_env(env)
    assert "secret-fixture" not in repr(endpoints) + endpoints["llm"].model_dump_json()
    env["MOCHI_LLM_URL"] = "http://public.invalid/no-tls"
    with pytest.raises(ValueError):
        endpoints_from_env(env)
