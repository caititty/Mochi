"""Transport admission/encoding adapters; domain events stay shared with the simulator."""

import json
from typing import Protocol

from app.gateway.device_policy import DeviceProfile, UnsupportedCapability
from app.gateway.frames import AudioFrameEvent
from app.speech.pcm import unpack_pcm


class DeviceAdapter(Protocol):
    profile: DeviceProfile

    def admit(self, event): ...
    def encode(self, message: dict) -> dict | None: ...
    def decode_audio(self, raw: bytes, session) -> AudioFrameEvent: ...


class SimulatorAdapter:
    def __init__(self, profile=None):
        self.profile = profile or DeviceProfile()

    def admit(self, event):
        if event.type in {"body_status", "cancel_ack"}:
            raise UnsupportedCapability("Body events require authenticated native transport")

    def encode(self, message):
        return message

    def decode_audio(self, raw, session):
        if not session.audio_enabled or not self.profile.capabilities.input_pcm:
            raise ValueError("Audio input is not negotiated")
        frame = unpack_pcm(raw)
        if len(frame.data) > min(1920, self.profile.capabilities.max_pcm_bytes):
            raise ValueError("Audio input exceeds negotiated frame limit")
        return AudioFrameEvent(
            device_id=session.device_id,
            session_id=session.session_id,
            turn_id=frame.turn_id,
            payload={
                "sequence": frame.sequence,
                "timestamp_ms": frame.timestamp_ms,
                "data": frame.data,
            },
        )


class BodyAdapter(SimulatorAdapter):
    def admit(self, event):
        allowed = {
            "body_status",
            "cancel_ack",
            "ping",
            "audio_ack",
            "playback_status",
            "action_result",
            "interrupt",
            "wakeup",
            "touch",
            "voice_input",
            "text_input",
        }
        if event.type not in allowed:
            raise UnsupportedCapability("Message is not available to Body credentials")
        caps = self.profile.capabilities
        if event.type == "text_input" and not caps.input_text:
            raise UnsupportedCapability("Text input not advertised")
        if event.type == "touch" and event.payload.area not in caps.touch_areas:
            raise UnsupportedCapability("Touch area not advertised")
        if event.type == "voice_input" and not caps.input_pcm:
            raise UnsupportedCapability("Microphone input not advertised")

    def encode(self, message):
        caps = self.profile.capabilities
        if message["type"] == "expression" and not caps.expressions:
            return None
        if message["type"] == "device_snapshot":
            payload = dict(message["payload"])
            payload.pop("provider_services", None)
            companion = payload.get("companion")
            if isinstance(companion, dict):
                companion = dict(companion)
                for key in ("persona", "persona_defaults"):
                    if isinstance(companion.get(key), dict):
                        companion[key] = {
                            k: v
                            for k, v in companion[key].items()
                            if k not in {"prompt_style", "custom_prompt"}
                        }
                payload["companion"] = companion
            message = {**message, "payload": payload}
        if message["type"] == "action":
            action = message["payload"]
            if (
                action["name"] not in caps.actions
                or action["duration_ms"] > caps.max_action_ms
                or action["intensity"] > caps.max_intensity
            ):
                raise ValueError("Outbound action exceeds negotiated capabilities")
        if len(json.dumps(message, ensure_ascii=False).encode()) > caps.max_json_bytes:
            raise ValueError("Outbound JSON exceeds negotiated limit")
        return message
