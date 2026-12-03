"""Small runnable Phase 1 probe, not the future Agent/Emotion/Behavior engines."""

from contextlib import aclosing
from uuid import uuid4

from app.config import Settings
from app.events import EventBus
from app.gateway.messages import DownExpression, DownPlan, UpText, UpTouch
from app.gateway.virtual import VirtualDevice
from app.providers.base import LLMRequest, Message
from app.providers.registry import create_mock_providers


async def run_smoke(settings: Settings) -> dict:
    providers = create_mock_providers(settings.provider)
    bus = EventBus(settings.event_queue_size, settings.event_timeout_s)
    device = VirtualDevice(bus)

    async def text(event: UpText):
        fragments = []
        request = LLMRequest(messages=[Message(role="user", content=event.payload.text)])
        async with aclosing(providers.llm_stream(request)) as stream:
            async for chunk in stream:
                fragments.append(chunk.text)
        await device.receive(
            DownPlan(
                type="behavior_plan",
                device_id=event.device_id,
                session_id=event.session_id,
                turn_id=event.turn_id,
                simulated=True,
                payload={
                    "text": "".join(fragments),
                    "emotion": "gentle",
                    "expression": {"name": "smile"},
                },
            )
        )

    async def touch(event: UpTouch):
        # Deliberately no LLM for simple touch. Body owns immediate tactile response.
        await device.receive(
            DownExpression(
                type="expression",
                device_id=event.device_id,
                session_id=event.session_id,
                turn_id=event.turn_id or uuid4(),
                simulated=True,
                payload={"name": "smile", "intensity": event.payload.strength},
            )
        )

    bus.subscribe("text_input", text)
    bus.subscribe("touch", touch)
    await bus.start()
    try:
        await device.send("text_input", {"text": "你好，麻薯"}, uuid4())
        await bus.drain()
        before_touch = providers.policy.total_calls
        await device.send("touch", {"area": "head", "strength": 0.7})
        await bus.drain()
        report = {
            "simulated": True,
            "protocol_version": "0.1-draft",
            "provider_calls": providers.policy.total_calls,
            "touch_provider_calls": providers.policy.total_calls - before_touch,
            "handler_failures": bus.failed_handlers,
            "responses": [m.model_dump(mode="json") for m in device.received],
        }
        if bus.failed_handlers or len(device.received) != 2:
            raise RuntimeError("Foundation smoke loop failed")
        return report
    finally:
        await bus.close()
