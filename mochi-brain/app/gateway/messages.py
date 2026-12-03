"""Draft Mochi extensions. Never treat these as an unmodified XiaoZhi endpoint."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from app.emotion.engine import EmotionState
from app.gateway.body_models import BodyStatus, CancelAck, DeviceView
from app.library.models import LibraryRequest, LibraryResult, ReminderNotice
from app.persona.engine import CompanionPreferences, PersonaConfig, PreferencesPatch

PROTOCOL_VERSION = "0.1-draft"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Empty(StrictModel):
    pass


class TextInput(StrictModel):
    text: str = Field(min_length=1, max_length=4000)
    speak: bool = False


class VoiceInput(StrictModel):
    state: Literal["start", "stop"]
    codec: Literal["opus", "pcm_s16le"] = "opus"
    sample_rate: Literal[16000, 24000, 48000] = 16000
    channels: Literal[1] = 1
    frame_duration_ms: Literal[20, 40, 60] = 60
    source: Literal["microphone", "fixture"] = "microphone"


class Touch(StrictModel):
    area: Literal["head", "back"]
    strength: float = Field(default=0.5, ge=0, le=1)


class Battery(StrictModel):
    percent: float = Field(ge=0, le=100)
    charging: bool = False


class Temperature(StrictModel):
    celsius: float = Field(ge=-40, le=125)
    safety_stop: bool = False


class DeviceStatus(StrictModel):
    connected: bool
    safety_stop: bool = False


class Playback(StrictModel):
    state: Literal["started", "finished", "cancelled"]


class AudioAck(StrictModel):
    sequence: int = Field(ge=0, le=10000)


class ActionResult(StrictModel):
    command_id: UUID
    status: Literal["completed", "rejected", "cancelled", "timeout"]


class Interrupt(StrictModel):
    reason: Literal["user", "new_turn", "safety"] = "user"


class SpeechAudio(StrictModel):
    state: Literal["start", "stop", "cancelled"]
    codec: Literal["opus", "pcm_s16le"]
    sample_rate: Literal[16000, 24000, 48000]
    channels: Literal[1] = 1


class Expression(StrictModel):
    name: Literal[
        "neutral", "smile", "curious", "sleepy", "thinking", "surprised", "gentle", "playful"
    ]
    intensity: float = Field(default=0.5, ge=0, le=1)


class Action(StrictModel):
    name: Literal["wag_tail", "nod", "blink_request", "rest"]
    intensity: float = Field(default=0.5, ge=0, le=1)
    duration_ms: int = Field(default=500, ge=1, le=3000)


class BehaviorPlan(StrictModel):
    text: str = Field(default="", max_length=4000)
    emotion: Literal[
        "happy", "curious", "surprised", "calm", "gentle", "playful", "thinking", "sleepy"
    ]
    intensity: float = Field(default=0.5, ge=0, le=1)
    voice_style: Literal["neutral", "cheerful", "soft"] = "neutral"
    expression: Expression
    action: Action | None = None
    source: Literal["mock", "local", "api"] = "mock"


class Configuration(StrictModel):
    do_not_disturb: bool = False


class Envelope(StrictModel):
    protocol_version: Literal["0.1-draft"] = PROTOCOL_VERSION
    device_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_.:-]+$")
    session_id: UUID
    turn_id: UUID | None = None
    message_id: UUID = Field(default_factory=uuid4)
    timestamp: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))


class TurnEnvelope(Envelope):
    # Required in both Pydantic validation AND the generated JSON Schema.
    turn_id: UUID


class UpText(TurnEnvelope):
    type: Literal["text_input"]
    payload: TextInput


class UpVoice(TurnEnvelope):
    type: Literal["voice_input"]
    payload: VoiceInput


class UpWakeup(Envelope):
    type: Literal["wakeup"]
    payload: Empty


class UpTouch(Envelope):
    type: Literal["touch"]
    payload: Touch


class UpBattery(Envelope):
    type: Literal["battery_status"]
    payload: Battery


class UpTemperature(Envelope):
    type: Literal["temperature_status"]
    payload: Temperature


class UpDevice(Envelope):
    type: Literal["device_status"]
    payload: DeviceStatus


class UpPlayback(TurnEnvelope):
    type: Literal["playback_status"]
    payload: Playback


class UpActionResult(TurnEnvelope):
    type: Literal["action_result"]
    payload: ActionResult


class UpInterrupt(TurnEnvelope):
    type: Literal["interrupt"]
    payload: Interrupt


class UpActionRequest(TurnEnvelope):
    type: Literal["action_request"]
    payload: Action


class UpPing(Envelope):
    type: Literal["ping"]
    payload: Empty


class UpAudioAck(TurnEnvelope):
    type: Literal["audio_ack"]
    payload: AudioAck


class Scene(StrictModel):
    name: Literal["normal", "study", "quiet", "rest"]


class Feedback(StrictModel):
    signal: Literal[
        "feedback_positive", "feedback_negative", "voice_calm", "voice_excited", "voice_low"
    ]


class IdleAdvance(StrictModel):
    seconds: int = Field(ge=1, le=3600)


class UpPersona(Envelope):
    type: Literal["persona_update"]
    payload: PersonaConfig


class UpPersonaReset(Envelope):
    type: Literal["persona_reset"]
    payload: Empty


class UpPreferences(Envelope):
    type: Literal["companion_settings"]
    payload: PreferencesPatch


class UpScene(Envelope):
    type: Literal["scene_update"]
    payload: Scene


class UpFeedback(Envelope):
    type: Literal["interaction_feedback"]
    payload: Feedback


class UpIdleAdvance(Envelope):
    type: Literal["idle_advance"]
    payload: IdleAdvance


class UpLibrary(Envelope):
    type: Literal["library_request"]
    payload: LibraryRequest


class UpBodyStatus(Envelope):
    type: Literal["body_status"]
    payload: BodyStatus


class UpCancelAck(TurnEnvelope):
    type: Literal["cancel_ack"]
    payload: CancelAck


Uplink = Annotated[
    UpText
    | UpVoice
    | UpWakeup
    | UpTouch
    | UpBattery
    | UpTemperature
    | UpDevice
    | UpPlayback
    | UpActionResult
    | UpInterrupt
    | UpActionRequest
    | UpPing
    | UpAudioAck
    | UpPersona
    | UpPersonaReset
    | UpPreferences
    | UpScene
    | UpFeedback
    | UpIdleAdvance
    | UpLibrary
    | UpBodyStatus
    | UpCancelAck,
    Field(discriminator="type"),
]


class DownSpeech(TurnEnvelope):
    type: Literal["speech_audio"]
    payload: SpeechAudio
    simulated: bool


class DownExpression(TurnEnvelope):
    type: Literal["expression"]
    payload: Expression
    simulated: bool


class DownAction(TurnEnvelope):
    type: Literal["action"]
    payload: Action
    simulated: bool


class DownPlan(TurnEnvelope):
    type: Literal["behavior_plan"]
    payload: BehaviorPlan
    simulated: bool


class CancelTarget(Interrupt):
    model_config = ConfigDict(
        json_schema_extra={
            "allOf": [
                {
                    "if": {"required": ["scope"], "properties": {"scope": {"const": "action"}}},
                    "then": {
                        "required": ["command_id"],
                        "properties": {"command_id": {"type": "string", "format": "uuid"}},
                    },
                }
            ]
        }
    )
    scope: Literal["turn", "action"] = "turn"
    command_id: UUID | None = None

    @model_validator(mode="after")
    def action_requires_identity(self):
        if self.scope == "action" and self.command_id is None:
            raise ValueError("Action cancellation requires command_id")
        return self


class DownCancel(TurnEnvelope):
    type: Literal["cancel"]
    payload: CancelTarget
    simulated: bool


class DownConfiguration(Envelope):
    type: Literal["configuration"]
    payload: Configuration
    simulated: bool


class CompanionView(StrictModel):
    emotion: EmotionState
    mood: Literal[
        "happy", "curious", "surprised", "calm", "gentle", "playful", "thinking", "sleepy"
    ]
    persona: PersonaConfig
    persona_defaults: PersonaConfig
    preferences: CompanionPreferences
    scene: Literal["normal", "study", "quiet", "rest"]
    queued_actions: int = Field(ge=0, le=8)
    active_action: str | None
    last_action_result: str | None
    last_notice: str | None
    simulated: Literal[True] = True


class DeviceSnapshot(StrictModel):
    state: Literal[
        "IDLE",
        "LISTENING",
        "THINKING",
        "SPEAKING",
        "TOUCH_REACTION",
        "OFFLINE",
        "LOW_BATTERY",
        "CHARGING",
        "SAFETY_STOP",
        "SLEEPING",
    ]
    connected: bool
    expression: Literal[
        "neutral", "smile", "curious", "sleepy", "thinking", "surprised", "gentle", "playful"
    ]
    battery_percent: float | None
    charging: bool | None
    temperature_c: float | None
    safety_stop: bool
    active_turn: UUID | None
    provider_calls: int
    estimated_input_tokens: int
    estimated_output_tokens: int
    last_response_ms: float | None
    last_intent: str | None = None
    first_token_ms: float | None = None
    first_audio_ms: float | None = None
    asr_ms: float | None = None
    audio_enabled: bool = False
    provider_mode: str = "mock"
    provider_services: dict[str, Literal["mock", "http"]] = Field(default_factory=dict)
    companion: CompanionView | None = None
    device: DeviceView | None = None
    body: BodyStatus | None = None


class DownStatus(Envelope):
    type: Literal["device_snapshot"]
    payload: DeviceSnapshot
    simulated: bool


class Receipt(StrictModel):
    event_id: UUID
    status: Literal["queued", "duplicate"]


class DownReceipt(Envelope):
    type: Literal["event_receipt"]
    payload: Receipt
    simulated: bool


class GatewayError(StrictModel):
    code: str
    message: str
    event_id: UUID | None = None


class DownError(Envelope):
    type: Literal["error"]
    payload: GatewayError
    simulated: bool


class TraceEvent(StrictModel):
    stage: str
    event_id: UUID


class DownTrace(Envelope):
    type: Literal["trace"]
    payload: TraceEvent
    simulated: bool


class DownPong(Envelope):
    type: Literal["pong"]
    payload: Empty
    simulated: bool


class TextDelta(StrictModel):
    text: str = Field(max_length=4000)
    sequence: int = Field(ge=0)
    source: Literal["mock", "local", "api"]


class DownTextDelta(TurnEnvelope):
    type: Literal["text_delta"]
    payload: TextDelta
    simulated: bool


class ASRText(StrictModel):
    text: str = Field(max_length=4000)
    source: Literal["mock", "api"]


class DownTranscript(TurnEnvelope):
    type: Literal["transcript"]
    payload: ASRText
    simulated: bool


class InputStatus(StrictModel):
    state: Literal["listening", "ended"]
    reason: Literal["start", "stop", "silence", "limit", "cancel"]


class DownInputStatus(TurnEnvelope):
    type: Literal["audio_input_status"]
    payload: InputStatus
    simulated: bool


class CompanionNotice(StrictModel):
    kind: Literal["boot", "greeting", "quiet", "study", "rest", "low_battery", "offline"]
    text: str = Field(max_length=300)


class DownCompanionNotice(Envelope):
    type: Literal["companion_notice"]
    payload: CompanionNotice
    simulated: bool


class DownLibrary(Envelope):
    type: Literal["library_result"]
    payload: LibraryResult
    simulated: bool


class DownReminder(Envelope):
    type: Literal["reminder_due"]
    payload: ReminderNotice
    simulated: bool


Downlink = Annotated[
    DownSpeech
    | DownExpression
    | DownAction
    | DownPlan
    | DownCancel
    | DownConfiguration
    | DownStatus
    | DownReceipt
    | DownError
    | DownTrace
    | DownPong
    | DownTextDelta
    | DownTranscript
    | DownInputStatus
    | DownCompanionNotice
    | DownLibrary
    | DownReminder,
    Field(discriminator="type"),
]
uplink_adapter = TypeAdapter(Uplink)
downlink_adapter = TypeAdapter(Downlink)
