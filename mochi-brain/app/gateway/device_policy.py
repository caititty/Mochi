"""Device capabilities and safety admission; never produces motor angles or PWM."""

import time
from dataclasses import dataclass

from app.gateway.body_models import BodyContext, DeviceCapabilities, DeviceView
from app.gateway.messages import Action


class UnsupportedCapability(ValueError):
    pass


@dataclass(frozen=True)
class DeviceProfile:
    kind: str = "simulator"
    transport_profile: str = "simulator-v1"
    capabilities: DeviceCapabilities = DeviceCapabilities(
        actions=("wag_tail", "nod", "blink_request", "rest"),
        expressions=(
            "neutral",
            "smile",
            "curious",
            "sleepy",
            "thinking",
            "surprised",
            "gentle",
            "playful",
        ),
        input_text=True,
        touch_areas=("head", "back"),
        audio_envelope="mochi-pcm-v1",
        input_pcm=True,
        output_sample_rates=(16000, 24000, 48000),
        max_action_ms=3000,
        max_json_bytes=65536,
        max_pcm_bytes=6400,
    )
    body_context: BodyContext | None = None
    allow_motion_requests: bool = True
    simulated: bool = True
    telemetry_timeout_s: float = 5
    cancel_timeout_s: float = 2


def telemetry_fresh(session):
    return session.profile.kind != "body" or (
        session.body_status is not None
        and time.monotonic() - session.body_received_at <= session.profile.telemetry_timeout_s
    )


def motion_block_reason(session):
    if not session.connected:
        return "offline"
    if session.safety_stop:
        return "safety_stop"
    if session.pending_cancels:
        return "awaiting_cancel_ack"
    if session.profile.kind == "body":
        if not session.profile.allow_motion_requests:
            return "motion_requests_disabled"
        if not telemetry_fresh(session):
            return "telemetry_missing_or_stale"
        status = session.body_status
        if status.active_transport == "offline" or status.device_state in {
            "booting",
            "sleep_pending",
            "fault",
        }:
            return "body_not_ready"
        age = (time.monotonic() - session.body_received_at) * 1000
        budget = session.profile.telemetry_timeout_s * 1000
        if (
            status.battery.sample_age_ms is None
            or status.core_sample_age_ms is None
            or status.battery.sample_age_ms + age > budget
            or status.core_sample_age_ms + age > budget
            or status.battery.temperature_C is None
            or status.core_temperature_C is None
            or status.battery.soc_percent is None
        ):
            return "sensor_data_missing_or_stale"
        if session.charging is not False:
            return "charging_or_charge_state_unknown"
        if status.safety_events_dropped:
            return "safety_event_gap"
    if session.battery_percent is None:
        return "battery_unknown"
    if session.battery_percent <= 10:
        return "low_battery"
    return None


def adjust_action(session, action: Action):
    caps = session.profile.capabilities
    if action.name not in caps.actions:
        raise UnsupportedCapability("Action is not supported by this device")
    if motion_block_reason(session):
        raise PermissionError("Device state does not allow action requests")
    return Action.model_validate(
        {
            **action.model_dump(),
            "duration_ms": min(action.duration_ms, caps.max_action_ms),
            "intensity": min(action.intensity, caps.max_intensity),
        }
    )


def expression_name(session, name):
    supported = session.profile.capabilities.expressions
    return name if name in supported else "neutral"


def device_view(session):
    reason = motion_block_reason(session)
    return DeviceView(
        kind=session.profile.kind,
        transport_profile=session.profile.transport_profile,
        capabilities=session.profile.capabilities,
        telemetry_fresh=telemetry_fresh(session),
        motion_allowed=reason is None,
        motion_block_reason=reason,
        awaiting_cancel_ack=bool(session.pending_cancels),
        execution_simulated=session.profile.simulated,
    )
