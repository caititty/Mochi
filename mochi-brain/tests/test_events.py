import asyncio
from uuid import uuid4

import pytest

from app.events import BackpressureError, EventBus
from app.gateway.messages import UpText
from app.observability import trace_id


def event(text="fixture"):
    return UpText(
        type="text_input",
        device_id="test",
        session_id=uuid4(),
        turn_id=uuid4(),
        payload={"text": text},
    )


async def test_ordered_delivery_and_trace_propagation():
    bus = EventBus()
    received, traces = [], []

    async def handler(message):
        received.append(message.payload.text)
        traces.append(trace_id.get())

    bus.subscribe("text_input", handler)
    await bus.start()
    messages = [event(str(i)) for i in range(3)]
    try:
        for message in messages:
            await bus.publish(message)
        await bus.drain()
        assert received == ["0", "1", "2"]
        assert traces == [str(m.message_id) for m in messages]
        assert trace_id.get() is None
    finally:
        await bus.close()


async def test_handler_failure_isolated_from_other_subscribers():
    bus = EventBus()
    received = []

    async def broken(message):
        raise ValueError("private content never logged")

    async def healthy(message):
        received.append(message)

    bus.subscribe("*", broken)
    bus.subscribe("text_input", healthy)
    await bus.start()
    try:
        await bus.publish(event())
        await bus.drain()
        assert bus.failed_handlers == 1
        assert len(received) == 1
    finally:
        await bus.close()


async def test_backpressure_and_shutdown_cancel_workers():
    bus = EventBus(capacity=1, timeout_s=0.02)
    entered, released = asyncio.Event(), asyncio.Event()

    async def long_handler(message):
        entered.set()
        # An Event wait still cooperates with worker cancellation.
        await released.wait()

    bus.subscribe("*", long_handler)
    await bus.start()
    try:
        await bus.publish(event("first"))
        await entered.wait()
        # Publish timeout must be shorter than the running handler's captured timeout.
        bus.timeout_s = 0.001
        await bus.publish(event("second"))
        with pytest.raises(BackpressureError):
            await bus.publish(event("third"))
    finally:
        await bus.close()
    assert all(s.task.done() for s in bus.subscriptions)


async def test_handler_timeout_and_subsequent_event():
    bus = EventBus(timeout_s=0.01)
    received = []

    async def handler(message):
        if message.payload.text == "slow":
            await asyncio.Event().wait()
        else:
            received.append(message.payload.text)

    bus.subscribe("*", handler)
    await bus.start()
    try:
        await bus.publish(event("slow"))
        await bus.publish(event("next"))
        await bus.drain()
        assert bus.failed_handlers == 1
        assert received == ["next"]
    finally:
        await bus.close()


async def test_lifecycle_guards():
    bus = EventBus()
    with pytest.raises(RuntimeError):
        await bus.publish(event())
    await bus.start()
    with pytest.raises(RuntimeError):
        bus.subscribe("*", lambda x: None)
    with pytest.raises(RuntimeError):
        await bus.start()
    await bus.close()
    await bus.close()
