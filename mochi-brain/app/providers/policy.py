"""Shared deadline, bounded retry, cancellation and in-memory usage accounting."""

import asyncio
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import aclosing
from dataclasses import dataclass
from time import perf_counter
from typing import TypeVar

from app.config import ProviderSettings
from app.observability import trace_id
from app.providers.base import Usage

T = TypeVar("T")


class ProviderError(RuntimeError):
    """Adapters translate vendor exceptions into sanitized error categories."""


class ProviderUnavailable(ProviderError):
    """Transient; retry only if no streamed output has escaped."""


class ProviderTimeout(ProviderError):
    pass


@dataclass
class CallRecord:
    service: str
    trace_id: str | None
    status: str = "error"
    attempts: int = 0
    elapsed_ms: float = 0
    usage: Usage | None = None


class ProviderPolicy:
    def __init__(self, settings: ProviderSettings):
        self.settings = settings
        # Bounded diagnostics, not durable billing records. No request or response bodies.
        self.records: deque[CallRecord] = deque(maxlen=1000)
        self.total_calls = 0

    def _start(self, name: str) -> CallRecord:
        self.total_calls += 1
        return CallRecord(name, trace_id.get())

    async def call(
        self, name: str, operation: Callable[[], Awaitable[T]], *, retry: bool = True
    ) -> T:
        record, start = self._start(name), perf_counter()
        try:
            async with asyncio.timeout(self.settings.timeout_s):
                retries = self.settings.max_retries if retry else 0
                for attempt in range(retries + 1):
                    record.attempts += 1
                    try:
                        result = await operation()
                        record.status = "ok"
                        record.usage = getattr(result, "usage", None)
                        return result
                    except ProviderUnavailable:
                        if attempt == retries:
                            raise
                        await asyncio.sleep(self.settings.retry_delay_s * (2**attempt))
        except TimeoutError:
            record.status = "timeout"
            raise ProviderTimeout(f"{name} deadline exceeded") from None
        except asyncio.CancelledError:
            record.status = "cancelled"
            raise
        finally:
            record.elapsed_ms = (perf_counter() - start) * 1000
            self.records.append(record)

    async def stream(
        self, name: str, operation: Callable[[], AsyncIterator[T]]
    ) -> AsyncIterator[T]:
        record, start, emitted = self._start(name), perf_counter(), False
        deadline = start + self.settings.timeout_s
        try:
            for attempt in range(self.settings.max_retries + 1):
                record.attempts += 1
                try:
                    # Do not hold an asyncio.timeout context across yield: it could cancel
                    # unrelated consumer work while the generator is suspended.
                    async with aclosing(operation()) as source:
                        while True:
                            remaining = deadline - perf_counter()
                            if remaining <= 0:
                                raise TimeoutError
                            try:
                                chunk = await asyncio.wait_for(anext(source), remaining)
                            except StopAsyncIteration:
                                break
                            emitted = True
                            if getattr(chunk, "usage", None) is not None:
                                record.usage = chunk.usage
                            yield chunk
                    record.status = "ok"
                    return
                except ProviderUnavailable:
                    if emitted or attempt == self.settings.max_retries:
                        raise
                    remaining = deadline - perf_counter()
                    if remaining <= 0:
                        raise TimeoutError from None
                    await asyncio.wait_for(
                        asyncio.sleep(self.settings.retry_delay_s * (2**attempt)), remaining
                    )
        except TimeoutError:
            record.status = "timeout"
            raise ProviderTimeout(f"{name} deadline exceeded") from None
        except (asyncio.CancelledError, GeneratorExit):
            record.status = "cancelled"
            raise
        finally:
            record.elapsed_ms = (perf_counter() - start) * 1000
            self.records.append(record)
