"""Explicit live LLM smoke check; never called by the Mock regression evaluator."""

from contextlib import aclosing
from time import perf_counter

from app.providers.base import LLMRequest, Message
from app.providers.http import HTTPLLM, endpoints_from_env
from app.providers.policy import ProviderPolicy


async def check_llm(settings):
    if settings.mode == "mock":
        raise ValueError("check-llm requires an explicit llm or http provider configuration")
    endpoint = endpoints_from_env(services=("LLM",))["llm"]
    provider = HTTPLLM(endpoint)
    policy = ProviderPolicy(settings.model_copy(update={"max_retries": 0}))
    request = LLMRequest(
        messages=[Message(role="user", content="请只回复：连接成功。")], max_output_tokens=32
    )
    text = ""
    final = False
    usage = None
    started = perf_counter()
    async with aclosing(policy.stream("llm", lambda: provider.stream(request))) as source:
        async for chunk in source:
            text += chunk.text
            final = final or chunk.final
            if chunk.usage:
                usage = chunk.usage.model_dump()
    key = endpoint.key.get_secret_value()
    if key and key in text:
        raise ValueError("Unexpected credential echo in provider response")
    if not final or not text.strip():
        raise ValueError("Provider returned no completed text response")
    return {
        "passed": True,
        "model": endpoint.model,
        "reply": text[:200],
        "usage": usage,
        "elapsed_ms": round((perf_counter() - started) * 1000, 2),
        "source": "api",
        "checked_services": ["llm"],
        "voice_checked": False,
    }
