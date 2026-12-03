"""Bounded in-process event bus. One ordered worker per subscription.

publish waits for enqueue, not execution. Backpressure is explicit; delivery to
multiple subscriptions is not transactional. No durable queue or hidden retries.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.gateway.frames import AudioFrameEvent, CompanionTickEvent, DocumentImportEvent
from app.gateway.messages import Uplink
from app.observability import trace_scope

log = logging.getLogger("mochi.events")
Handler = Callable[
    [Uplink | AudioFrameEvent | CompanionTickEvent | DocumentImportEvent], Awaitable[None]
]


class BackpressureError(RuntimeError):
    pass


@dataclass
class Subscription:
    kind: str
    handler: Handler
    queue: asyncio.Queue
    task: asyncio.Task | None = None


class EventBus:
    def __init__(self, capacity: int = 32, timeout_s: float = 1.0):
        if capacity < 1 or timeout_s <= 0:
            raise ValueError("capacity and timeout must be positive")
        self.capacity, self.timeout_s = capacity, timeout_s
        self.subscriptions: list[Subscription] = []
        self.started = False
        self.failed_handlers = 0

    def subscribe(self, kind: str, handler: Handler) -> None:
        if self.started:
            raise RuntimeError("Subscribe before starting the bus")
        self.subscriptions.append(Subscription(kind, handler, asyncio.Queue(self.capacity)))

    async def start(self) -> None:
        if self.started:
            raise RuntimeError("Bus already started")
        self.started = True
        for sub in self.subscriptions:
            sub.task = asyncio.create_task(self._worker(sub), name=f"mochi:{sub.kind}")

    async def _worker(self, sub: Subscription) -> None:
        while True:
            event = await sub.queue.get()
            try:
                with trace_scope(str(event.message_id)):
                    await asyncio.wait_for(sub.handler(event), timeout=self.timeout_s)
            except asyncio.CancelledError:
                raise
            except Exception:
                self.failed_handlers += 1
                log.warning("event_handler_failed")
            finally:
                sub.queue.task_done()

    async def publish(
        self, event: Uplink | AudioFrameEvent | CompanionTickEvent | DocumentImportEvent
    ) -> None:
        if not self.started:
            raise RuntimeError("Bus is not running")
        for sub in self.subscriptions:
            if sub.kind in ("*", event.type):
                try:
                    await asyncio.wait_for(sub.queue.put(event), timeout=self.timeout_s)
                except TimeoutError as exc:
                    raise BackpressureError("Event queue is full") from exc

    async def drain(self) -> None:
        await asyncio.wait_for(
            asyncio.gather(*(s.queue.join() for s in self.subscriptions)), self.timeout_s * 2
        )

    async def close(self) -> None:
        self.started = False
        for sub in self.subscriptions:
            if sub.task:
                sub.task.cancel()
        await asyncio.gather(
            *(s.task for s in self.subscriptions if s.task), return_exceptions=True
        )
        # Shutdown discards pending ephemeral events explicitly.
        for sub in self.subscriptions:
            while not sub.queue.empty():
                sub.queue.get_nowait()
                sub.queue.task_done()
