import json
from uuid import uuid4

import httpx
import pytest

from app.agent.harness import AgentHarness, AgentInput
from app.config import LibrarySettings, ProviderSettings
from app.library.runtime import LibraryRuntime
from app.providers.base import TextChunk, ToolCall
from app.providers.http import (
    Endpoint,
    HTTPEmbedding,
    HTTPRerank,
    HTTPSearch,
    optional_endpoints_from_env,
)
from app.providers.policy import ProviderError
from app.providers.registry import create_mock_providers
from app.storage.library import LibraryStore


def endpoint():
    return Endpoint(url="https://fixture.invalid/api", model="fixture-model", key="fixture-secret")


async def test_embedding_http_contract_sorts_indexes_and_rejects_bad_vectors():
    def handle(request):
        assert request.headers["authorization"] == "Bearer fixture-secret"
        assert json.loads(request.content)["input"] == ["a", "b"]
        return httpx.Response(
            200,
            json={
                "model": "fixture-model",
                "data": [{"index": 1, "embedding": [0, 1]}, {"index": 0, "embedding": [1, 0]}],
            },
        )

    response = await HTTPEmbedding(endpoint(), httpx.MockTransport(handle)).embed(["a", "b"])
    assert response.vectors == [[1, 0], [0, 1]] and not response.simulated


@pytest.mark.parametrize(
    "data",
    [
        {"data": [{"index": 0, "embedding": [0, 0]}]},
        {"data": [{"index": 1, "embedding": [1, 0]}]},
        {"data": []},
        {"data": [{"index": 0, "embedding": [1, 0]}], "model": "different"},
    ],
)
async def test_embedding_rejects_invalid_contract(data):
    provider = HTTPEmbedding(
        endpoint(), httpx.MockTransport(lambda _: httpx.Response(200, json=data))
    )
    with pytest.raises(ProviderError):
        await provider.embed(["text"])


async def test_rerank_search_contracts_and_invalid_indexes_urls():
    rank = HTTPRerank(
        endpoint(),
        httpx.MockTransport(
            lambda _: httpx.Response(
                200, json={"items": [{"index": 1, "score": 0.9}, {"index": 0, "score": 0.1}]}
            )
        ),
    )
    assert (await rank.rerank("q", ["a", "b"])).items[0].index == 1
    invalid = HTTPRerank(
        endpoint(),
        httpx.MockTransport(
            lambda _: httpx.Response(200, json={"items": [{"index": 2, "score": 1}]})
        ),
    )
    with pytest.raises(ProviderError):
        await invalid.rerank("q", ["a"])
    search = HTTPSearch(
        endpoint(),
        httpx.MockTransport(
            lambda _: httpx.Response(
                200,
                json={
                    "hits": [
                        {
                            "title": "source",
                            "url": "https://fixture.invalid/source",
                            "snippet": "text",
                        }
                    ]
                },
            )
        ),
    )
    assert not (await search.search("q")).simulated
    invalid = HTTPSearch(
        endpoint(),
        httpx.MockTransport(
            lambda _: httpx.Response(
                200,
                json={"hits": [{"title": "x", "url": "javascript:alert(1)", "snippet": "text"}]},
            )
        ),
    )
    with pytest.raises(ProviderError):
        await invalid.search("q")


@pytest.mark.parametrize(
    "env",
    [
        {"MOCHI_EMBEDDING_URL": "https://fixture.invalid/api"},
        {"MOCHI_RERANK_MODEL": "model"},
        {"MOCHI_SEARCH_MODEL": "model", "MOCHI_SEARCH_URL": "http://remote.invalid/api"},
        {
            "MOCHI_SEARCH_MODEL": "model",
            "MOCHI_SEARCH_URL": "https://fixture.invalid/api?key=secret",
        },
    ],
)
def test_optional_services_fail_closed_when_partially_configured(env):
    with pytest.raises(ValueError):
        optional_endpoints_from_env(env)
    assert optional_endpoints_from_env({}) == {}


class RemoteLLM:
    is_remote = True

    def __init__(self):
        self.requests = []
        self.tool = False

    async def stream(self, request):
        self.requests.append(request)
        if self.tool:
            yield TextChunk(
                tool_calls=[ToolCall(id="1", name="memory_query", arguments={"query": "秘密"})],
                simulated=False,
            )
        else:
            yield TextChunk(text="回答。", simulated=False, final=True)


async def test_private_memory_and_local_tool_results_never_reenter_remote_context():
    store = LibraryStore()
    providers = create_mock_providers(ProviderSettings())
    llm = RemoteLLM()
    providers.llm = llm
    library = LibraryRuntime(store, "owner", providers, LibrarySettings())
    identity = library.memory.add("semantic", "秘密", "秘密内容 PRIVATE-MEMORY")
    library.memory.decide(identity, 1, True)
    harness = AgentHarness(providers, library=library, session_id=str(uuid4()))
    reply = [part async for part in harness.stream(AgentInput(text="记忆：秘密"))]
    harness.commit("记忆：秘密", "".join(part.text for part in reply), str(uuid4()))
    assert not harness.history and not llm.requests
    llm.tool = True
    parts = [part async for part in harness.stream(AgentInput(text="秘密是什么？"))]
    assert "PRIVATE-MEMORY" in "".join(part.text for part in parts)
    harness.commit("秘密是什么？", "".join(part.text for part in parts), str(uuid4()))
    assert not harness.history
    llm.tool = False
    [part async for part in harness.stream(AgentInput(text="你好"))]
    assert all(
        "PRIVATE-MEMORY" not in message.content
        for request in llm.requests
        for message in request.messages
    )
    assert library.memory.history()[0]["turn_count"] == 2
    store.close()


async def test_explicit_memory_export_setting_and_context_budget():
    store = LibraryStore()
    providers = create_mock_providers(ProviderSettings())
    providers.llm = RemoteLLM()
    library = LibraryRuntime(store, "owner", providers, LibrarySettings())
    identity = library.memory.add("semantic", "偏好", "秘密内容 PRIVATE-MEMORY")
    library.memory.decide(identity, 1, True)
    harness = AgentHarness(
        providers, context_chars=1200, library=library, allow_external_memories=True
    )
    context = harness.context("秘密")
    assert sum(len(message.content) for message in context) <= 1200
    assert any("PRIVATE-MEMORY" in message.content for message in context)
    store.close()
