"""Explicit mirror of the read-only Body 0.2 status contract, plus native negotiation."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_JS_INTEGER = 9007199254740991


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False, strict=True)


class BodyContext(Model):
    boot_nonce: str = Field(pattern=r"^[0-9a-f]{32}$")
    session_nonce: str = Field(pattern=r"^[0-9a-f]{32}$")
    session_epoch: int = Field(ge=1, le=MAX_JS_INTEGER)


class BodyBattery(Model):
    soc_percent: float | None = Field(ge=0, le=100)
    charging_state: Literal["unknown", "not_charging", "charging", "done", "fault"]
    temperature_C: float | None = Field(ge=-40, le=125)
    sample_age_ms: int | None = Field(ge=0, le=MAX_JS_INTEGER)


class BodyWifi(Model):
    state: Literal["disabled", "unprovisioned", "connecting", "connected", "no_internet", "error"]
    rssi_dbm: int | None = Field(ge=-200, le=0)
    profile_type: Literal["home", "phone_hotspot", "unknown"]


class BodyLTE(Model):
    state: Literal["not_present", "powered_off", "registering", "connected", "denied", "fault"]
    rat: Literal["LTE", "GSM"] | None
    rssi_dbm: float | None
    rsrp_dbm: float | None
    rsrq_db: float | None
    sinr_db: float | None


class BodySafetyEvent(Model):
    event_id: int = Field(ge=0, le=MAX_JS_INTEGER)
    code: Literal[
        "battery_hot",
        "core_hot",
        "sensor_invalid",
        "overcurrent",
        "actuator_jam",
        "low_battery",
        "hardware_trip",
    ]
    latched: bool
    device_time_ms: int = Field(ge=0, le=MAX_JS_INTEGER)


class BodyActionState(Model):
    state: Literal["idle", "accepted", "running", "completed", "rejected", "cancelled", "fault"]
    source: Literal["ble", "brain"] | None
    seq: int | None = Field(ge=1, le=4294967295)
    command_id: UUID | None


class BodyStatus(BodyContext):
    protocol_version: Literal["body-mgmt/0.2-draft"]
    uptime_ms: int = Field(ge=0, le=MAX_JS_INTEGER)
    battery: BodyBattery
    core_temperature_C: float | None = Field(ge=-40, le=125)
    core_sample_age_ms: int | None = Field(ge=0, le=MAX_JS_INTEGER)
    wifi: BodyWifi
    lte: BodyLTE
    active_transport: Literal["offline", "wifi", "lte"]
    device_state: Literal["booting", "idle", "listening", "speaking", "sleep_pending", "fault"]
    requested_volume_percent: int = Field(ge=0, le=100)
    applied_volume_percent: int = Field(ge=0, le=100)
    requested_brightness_percent: int = Field(ge=0, le=100)
    applied_brightness_percent: int = Field(ge=0, le=100)
    firmware_version: str = Field(max_length=64)
    safety_latched: bool
    safety_events: tuple[BodySafetyEvent, ...] = Field(max_length=8)
    safety_events_dropped: int = Field(ge=0, le=MAX_JS_INTEGER)
    action: BodyActionState
    simulated: bool


class DeviceCapabilities(Model):
    model_config = ConfigDict(
        json_schema_extra={
            "allOf": [
                {
                    "if": {
                        "required": ["expressions"],
                        "properties": {"expressions": {"minItems": 1}},
                    },
                    "then": {"properties": {"expressions": {"contains": {"const": "neutral"}}}},
                },
                {
                    "if": {
                        "anyOf": [
                            {
                                "required": ["input_pcm"],
                                "properties": {"input_pcm": {"const": True}},
                            },
                            {
                                "required": ["output_sample_rates"],
                                "properties": {"output_sample_rates": {"minItems": 1}},
                            },
                        ]
                    },
                    "then": {
                        "required": ["audio_envelope"],
                        "properties": {"audio_envelope": {"const": "mochi-pcm-v1"}},
                    },
                },
            ]
        }
    )
    actions: tuple[Literal["wag_tail", "nod", "blink_request", "rest"], ...] = Field(
        default=(), json_schema_extra={"uniqueItems": True}
    )
    expressions: tuple[
        Literal[
            "neutral", "smile", "curious", "sleepy", "thinking", "surprised", "gentle", "playful"
        ],
        ...,
    ] = Field(default=("neutral",), json_schema_extra={"uniqueItems": True})
    input_text: bool = False
    touch_areas: tuple[Literal["head", "back"], ...] = Field(
        default=(), json_schema_extra={"uniqueItems": True}
    )
    audio_envelope: Literal["mochi-pcm-v1"] | None = None
    input_pcm: bool = False
    output_sample_rates: tuple[Literal[16000, 24000, 48000], ...] = Field(
        default=(), json_schema_extra={"uniqueItems": True}
    )
    max_action_ms: int = Field(default=2000, ge=1, le=3000)
    max_intensity: float = Field(default=1, ge=0, le=1)
    max_json_bytes: int = Field(default=16384, ge=16384, le=65536)
    max_pcm_bytes: int = Field(default=1920, ge=320, le=6400, multiple_of=2)
    cancel_ack: bool = False

    @model_validator(mode="after")
    def consistent(self):
        for name in ("actions", "expressions", "touch_areas", "output_sample_rates"):
            values = getattr(self, name)
            if len(values) != len(set(values)):
                raise ValueError("Duplicate device capability")
        if self.expressions and "neutral" not in self.expressions:
            raise ValueError("Display devices must support neutral fallback")
        if (self.input_pcm or self.output_sample_rates) and self.audio_envelope is None:
            raise ValueError("PCM requires a negotiated turn envelope")
        return self


class BodyCapabilities(DeviceCapabilities):
    """Native profile restrictions must be visible to independent JSON Schema clients."""

    actions: tuple[Literal["wag_tail", "blink_request"], ...] = Field(
        default=(), json_schema_extra={"uniqueItems": True}
    )
    max_action_ms: int = Field(default=2000, ge=1, le=2000)
    cancel_ack: Literal[True]

    @field_validator("cancel_ack", mode="before")
    @classmethod
    def explicit_boolean_ack(cls, value):
        if value is not True:
            raise ValueError("Body must explicitly implement cancellation acknowledgements")
        return value


class BodyHello(Model):
    type: Literal["hello"]
    protocol_version: Literal["0.1-draft"]
    transport_profile: Literal["mochi-body-v1-draft"]
    device_id: str = Field(min_length=6, max_length=64, pattern=r"^body:[a-zA-Z0-9_.:-]+$")
    firmware_version: str = Field(min_length=1, max_length=64)
    body_context: BodyContext
    capabilities: BodyCapabilities


class CancelAck(Model):
    cancel_id: UUID
    scope: Literal["turn", "action"]
    command_id: UUID | None = None


class DeviceView(Model):
    kind: Literal["simulator", "body"]
    transport_profile: str
    capabilities: DeviceCapabilities
    telemetry_fresh: bool
    motion_allowed: bool
    motion_block_reason: str | None
    awaiting_cancel_ack: bool
    execution_simulated: bool
    hardware_verified: Literal[False] = False
