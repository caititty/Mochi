"""Synthetic-only regression for explicit LLM-only configuration and secret loading."""

import json
from uuid import uuid4

import httpx
import pytest
from test_websocket import connected

from app.config import ProviderSettings, Settings
from app.local_env import load_private_env
from app.main import create_app
from app.providers.base import TextChunk, Usage
from app.providers.http import HTTPLLM, endpoints_from_env
from app.providers.policy import ProviderError
from app.providers.probe import check_llm
from app.providers.registry import create_providers


@pytest.fixture
def llm_environment(monkeypatch):
    for key, value in {
        "MOCHI_LLM_URL": "https://fixture.invalid/chat/completions",
        "MOCHI_LLM_MODEL": "fixture-model",
        "MOCHI_LLM_API_KEY": "secret-fixture",
    }.items():
        monkeypatch.setenv(key, value)
    for service in ("ASR", "TTS", "EMBEDDING", "RERANK", "SEARCH"):
        monkeypatch.setenv(f"MOCHI_{service}_URL", "http://bad.invalid/unused")
        monkeypatch.setenv(f"MOCHI_{service}_MODEL", "unused")


def test_llm_mode_requires_only_explicit_llm_config(llm_environment):
    providers = create_providers(ProviderSettings(mode="llm"))
    assert providers.llm.is_remote
    assert all(
        not getattr(getattr(providers, name), "is_remote", False)
        for name in ("asr", "tts", "embedding", "reranker", "searcher")
    )
    with pytest.raises(ValueError):
        create_providers(ProviderSettings(mode="http"))
    assert not getattr(create_providers(ProviderSettings()).llm, "is_remote", False)


def test_llm_endpoint_subset_does_not_silently_fill_other_services():
    with pytest.raises(ValueError):
        endpoints_from_env({}, services=("LLM",))
    result = endpoints_from_env(
        {
            "MOCHI_LLM_URL": "https://fixture.invalid/chat/completions",
            "MOCHI_LLM_MODEL": "fixture",
            "MOCHI_LLM_API_KEY": "private-fixture",
        },
        services=("LLM",),
    )
    assert list(result) == ["llm"] and "private-fixture" not in repr(result)
    with pytest.raises(ValueError):
        endpoints_from_env(
            {"MOCHI_LLM_URL": "https://fixture.invalid/#fragment", "MOCHI_LLM_MODEL": "fixture"},
            services=("LLM",),
        )


def private_file(path, contents):
    path.write_text(contents)
    path.chmod(0o600)
    return path


def test_private_env_is_explicit_literal_and_environment_wins(tmp_path):
    path = private_file(
        tmp_path / "private.env",
        '# private fixture\nMOCHI_LLM_MODEL="fixture"\nMOCHI_LLM_API_KEY=secret-fixture\n'
        "MOCHI_DATA_DIR=$(this-is-never-executed)\n",
    )
    env = {"MOCHI_LLM_MODEL": "existing"}
    load_private_env(path, env)
    assert env["MOCHI_LLM_MODEL"] == "existing" and env["MOCHI_LLM_API_KEY"] == "secret-fixture"
    assert env["MOCHI_DATA_DIR"] == "$(this-is-never-executed)"


@pytest.mark.parametrize(
    "raw",
    [
        "MOCHI_LLM_API_KEY=secret-fixture\nBAD=secret-fixture",
        "MOCHI_LLM_MODEL=one\nMOCHI_LLM_MODEL=two",
        "export MOCHI_LLM_MODEL=x",
        'MOCHI_LLM_MODEL="unterminated',
        "MOCHI_LLM_MODEL=bad\0value",
    ],
)
def test_bad_env_is_redacted_and_never_partially_applied(tmp_path, raw):
    env = {}
    path = private_file(tmp_path / "private.env", raw)
    with pytest.raises(ValueError) as error:
        load_private_env(path, env)
    assert not env and "secret-fixture" not in str(error.value)


def test_private_file_permissions_and_size_are_enforced(tmp_path):
    path = tmp_path / "private.env"
    path.write_text("MOCHI_LLM_API_KEY=secret-fixture")
    path.chmod(0o644)
    with pytest.raises(ValueError, match="owner-only"):
        load_private_env(path, {})
    path = private_file(path, "x" * 65537)
    with pytest.raises(ValueError, match="size"):
        load_private_env(path, {})


async def test_probe_refuses_mock_without_any_network():
    with pytest.raises(ValueError, match="explicit"):
        await check_llm(ProviderSettings())


async def test_probe_uses_small_synthetic_text_and_returns_provider_usage(
    llm_environment, monkeypatch
):
    async def stream(provider, request):
        assert request.max_output_tokens == 32 and not request.tools
        yield TextChunk(text="连接成功。", simulated=False)
        yield TextChunk(final=True, simulated=False, usage=Usage(input_tokens=12, output_tokens=4))

    monkeypatch.setattr(HTTPLLM, "stream", stream)
    result = await check_llm(ProviderSettings(mode="llm"))
    assert result["passed"] and result["source"] == "api"
    assert result["usage"]["input_tokens"] == 12 and not result["voice_checked"]


async def test_probe_rejects_secret_echo(llm_environment, monkeypatch):
    async def stream(provider, request):
        yield TextChunk(text="secret-fixture", final=True, simulated=False)

    monkeypatch.setattr(HTTPLLM, "stream", stream)
    with pytest.raises(ValueError, match="credential echo"):
        await check_llm(ProviderSettings(mode="llm"))


async def test_llm_mode_real_adapter_contract_text_and_voice_gates(
    tmp_path, llm_environment, monkeypatch
):
    seen = []

    def handler(request):
        seen.append(request)
        body = json.loads(request.content)
        assert body["model"] == "fixture-model" and body["tools"]
        assert request.headers["authorization"] == "Bearer secret-fixture"
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text=(
                "data: "
                + json.dumps({"choices": [{"delta": {"content": "来自测试服务的文字回复。"}}]})
                + "\n\n"
                'data: {"choices":[],"usage":{"prompt_tokens":24,"completion_tokens":8}}\n\n'
                "data: [DONE]\n\n"
            ),
        )

    original = HTTPLLM.__init__

    def init(provider, endpoint, transport=None):
        original(provider, endpoint, httpx.MockTransport(handler))

    monkeypatch.setattr(HTTPLLM, "__init__", init)
    app = create_app(Settings(data_dir=tmp_path, provider=ProviderSettings(mode="llm")))
    async with app.router.lifespan_context(app):
        async with connected(app) as socket:
            await socket.send(
                socket.event("text_input", {"text": "你好", "speak": True}, str(uuid4()))
            )
            plan = await socket.until("behavior_plan")
            assert plan["payload"]["source"] == "api" and "测试服务" in plan["payload"]["text"]
            session = next(iter(app.state.hub.sessions.values()))
            assert [r.service for r in session.providers.policy.records] == ["llm"]
            assert not any(m["type"] == "speech_audio" for m in socket.history)
            await socket.send(
                socket.event(
                    "voice_input",
                    {
                        "state": "start",
                        "codec": "pcm_s16le",
                        "sample_rate": 16000,
                        "source": "microphone",
                    },
                    str(uuid4()),
                )
            )
            await socket.until("error", lambda m: m["payload"]["code"] == "voice_not_configured")
            assert len(seen) == 1 and session.capture is None


async def test_probe_failure_never_switches_to_mock(llm_environment, monkeypatch):
    async def broken(provider, request):
        raise ProviderError("fixed sanitized failure")
        yield

    monkeypatch.setattr(HTTPLLM, "stream", broken)
    with pytest.raises(ProviderError):
        await check_llm(ProviderSettings(mode="llm"))


async def test_llm_mode_private_memory_query_does_not_call_remote_model(
    tmp_path, llm_environment, monkeypatch
):
    async def forbidden(provider, request):
        raise AssertionError("Private memory must stay local")
        yield

    monkeypatch.setattr(HTTPLLM, "stream", forbidden)
    app = create_app(Settings(data_dir=tmp_path, provider=ProviderSettings(mode="llm")))
    async with app.router.lifespan_context(app):
        async with connected(app) as socket:
            session = next(iter(app.state.hub.sessions.values()))
            identity = session.library.memory.add("semantic", "饮料", "我喜欢抹茶")
            session.library.memory.decide(identity, 1, True)
            await socket.send(socket.event("text_input", {"text": "记忆：抹茶"}, str(uuid4())))
            plan = await socket.until("behavior_plan")
            assert plan["payload"]["source"] == "local" and "抹茶" in plan["payload"]["text"]
            assert session.providers.policy.total_calls == 0


def test_llm_profile_keeps_private_exports_disabled():
    from pathlib import Path

    from app.config import load_settings

    root = Path(__file__).resolve().parents[1]
    settings = load_settings(root / "config/llm-local.yaml", environ={})
    assert settings.provider.mode == "llm" and settings.provider.timeout_s == 30
    assert settings.provider.max_retries == 0
    assert (
        not settings.library.allow_external_documents
        and not settings.library.allow_external_memories
    )
