"""In-process virtual transport for Phase 1 smoke tests (not a WebSocket server)."""

from uuid import UUID, uuid4

from app.events import EventBus
from app.gateway.messages import Downlink, Uplink, downlink_adapter, uplink_adapter


class VirtualDevice:
    def __init__(self, bus: EventBus, device_id: str = "virtual-mochi"):
        self.bus = bus
        self.device_id = device_id
        self.session_id = uuid4()
        self.received: list[Downlink] = []

    async def send(self, kind: str, payload: dict, turn_id: UUID | None = None) -> Uplink:
        event = uplink_adapter.validate_python(
            {
                "device_id": self.device_id,
                "session_id": self.session_id,
                "turn_id": turn_id,
                "type": kind,
                "payload": payload,
            }
        )
        # Round trip JSON so the demo does not bypass the wire schema.
        event = uplink_adapter.validate_json(event.model_dump_json())
        await self.bus.publish(event)
        return event

    async def receive(self, message: Downlink) -> None:
        validated = downlink_adapter.validate_json(message.model_dump_json())
        if validated.device_id != self.device_id or validated.session_id != self.session_id:
            raise ValueError("Device/session mismatch")
        self.received.append(validated)
