"""Session-scoped device event handlers shared by every WebSocket client.

Phase 4 combines validated companion engines with the cancellable Agent/voice pipeline.
"""

import asyncio
import secrets
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from time import perf_counter
from uuid import UUID, uuid4

from app.agent.harness import AgentHarness, AgentInput, route
from app.behavior.runtime import CompanionRuntime
from app.config import Settings
from app.gateway.body_models import BodyStatus
from app.gateway.body_runtime import BodyCoordinator, cancellation_deadline
from app.gateway.companion import CompanionCoordinator, companion_mood, companion_view, present
from app.gateway.device_policy import DeviceProfile, device_view, expression_name
from app.gateway.frames import AudioFrameEvent, CompanionTickEvent, DocumentImportEvent
from app.gateway.library import LibraryCoordinator
from app.gateway.messages import (
    DeviceSnapshot,
    Downlink,
    Uplink,
    UpText,
    downlink_adapter,
)
from app.library.runtime import LibraryRuntime
from app.observability import trace_scope
from app.providers.base import ASRRequest
from app.providers.registry import Providers, create_providers
from app.speech.capture import VoiceCapture
from app.speech.output import AudioOutput
from app.speech.pipeline import run_pipeline
from app.storage.companion import CompanionStore
from app.storage.library import LibraryStore

# Simulator demonstration threshold, not a physical Body safety specification.
SIMULATOR_TEMPERATURE_LIMIT_C = 45


@dataclass
class DeviceSession:
    device_id: str
    session_id: UUID
    providers: Providers
    outgoing: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(64))
    closed: asyncio.Event = field(default_factory=asyncio.Event)
    connected: bool = True
    safety_stop: bool = False
    profile: DeviceProfile = field(default_factory=DeviceProfile)
    body_status: BodyStatus | None = None
    body_received_at: float = 0
    body_uptime_ms: int = 0
    pending_cancels: dict = field(default_factory=dict)
    acknowledged_cancels: deque = field(default_factory=lambda: deque(maxlen=32))
    cancel_timer: asyncio.Task | None = None
    close_code: int = 1001
    battery_percent: float | None = 80
    charging: bool | None = False
    temperature_c: float | None = 28
    expression: str = "neutral"
    active_turn: UUID | None = None
    reply_task: asyncio.Task | None = None
    reaction_task: asyncio.Task | None = None
    seen_messages: OrderedDict = field(default_factory=OrderedDict)
    seen_turns: OrderedDict = field(default_factory=OrderedDict)
    pending_actions: dict = field(default_factory=dict)
    estimated_input_tokens: int = 0
    estimated_output_tokens: int = 0
    last_response_ms: float | None = None
    touch_reacting: bool = False
    audio_enabled: bool = False
    phase: str = "THINKING"
    capture: VoiceCapture | None = None
    capture_timer: asyncio.Task | None = None
    audio_output: AudioOutput | None = None
    agent: AgentHarness | None = None
    last_intent: str | None = None
    first_token_ms: float | None = None
    first_audio_ms: float | None = None
    asr_ms: float | None = None
    provider_mode: str = "mock"
    companion: CompanionRuntime | None = None
    last_sent_expression: str | None = None
    battery_warning: bool = False
    library: LibraryRuntime | None = None
    library_task: asyncio.Task | None = None
    library_token: str = field(default_factory=lambda: secrets.token_urlsafe(24), repr=False)
    uploading: bool = False
    reminder_sent: dict = field(default_factory=dict)

    def emit(
        self, kind: str, payload: dict, turn_id: UUID | None = None, message_id: UUID | None = None
    ) -> Downlink:
        message = downlink_adapter.validate_python(
            {
                "type": kind,
                "device_id": self.device_id,
                "session_id": self.session_id,
                "turn_id": turn_id,
                "payload": payload,
                "simulated": self.profile.simulated,
                **({"message_id": message_id} if message_id else {}),
            }
        )
        if kind == "cancel" and self.profile.kind == "body" and not self.closed.is_set():
            self.pending_cancels[message.message_id] = (
                turn_id,
                message.payload.scope,
                message.payload.command_id,
            )
            if len(self.pending_cancels) > 16:
                self.closed.set()
            if self.cancel_timer is None:
                self.cancel_timer = asyncio.create_task(cancellation_deadline(self))
        if not self.closed.is_set():
            try:
                self.outgoing.put_nowait(message.model_dump(mode="json"))
            except asyncio.QueueFull:
                # Disconnect a slow receiver instead of leaking memory or dropping cancel.
                self.closed.set()
        return message

    def snapshot(self) -> DeviceSnapshot:
        state = "IDLE"
        if self.charging:
            state = "CHARGING"
        elif self.battery_percent is not None and self.battery_percent <= 20:
            state = "LOW_BATTERY"
        if self.touch_reacting:
            state = "TOUCH_REACTION"
        if self.active_turn:
            state = self.phase
        if not self.connected:
            state = "OFFLINE"
        if self.safety_stop:
            state = "SAFETY_STOP"
        view = companion_view(self) if self.companion else None
        if self.companion:
            state = self.companion.behavior.state
        return DeviceSnapshot(
            state=state,
            connected=self.connected,
            expression=self.expression,
            battery_percent=self.battery_percent,
            charging=self.charging,
            temperature_c=self.temperature_c,
            safety_stop=self.safety_stop,
            active_turn=self.active_turn,
            provider_calls=self.providers.policy.total_calls,
            estimated_input_tokens=self.estimated_input_tokens,
            estimated_output_tokens=self.estimated_output_tokens,
            last_response_ms=self.last_response_ms,
            last_intent=self.last_intent,
            first_token_ms=self.first_token_ms,
            first_audio_ms=self.first_audio_ms,
            asr_ms=self.asr_ms,
            audio_enabled=self.audio_enabled,
            provider_mode=self.provider_mode,
            provider_services=self.providers.service_modes,
            companion=view,
            device=device_view(self),
            body=self.body_status,
        )

    def status(self):
        snapshot = self.snapshot()
        self.expression = expression_name(self, self.expression)
        if self.companion and self.expression != self.last_sent_expression:
            self.emit("expression", {"name": self.expression}, self.active_turn or uuid4())
            self.last_sent_expression = self.expression
        self.emit("device_snapshot", snapshot.model_dump())

    def trace(self, stage: str, event: Uplink):
        self.emit("trace", {"stage": stage, "event_id": event.message_id}, event.turn_id)

    def error(self, code: str, message: str, event: Uplink | None = None):
        self.emit(
            "error",
            {"code": code, "message": message, "event_id": event.message_id if event else None},
            event.turn_id if event else None,
        )


class DeviceHub(BodyCoordinator, CompanionCoordinator, LibraryCoordinator):
    def __init__(
        self,
        settings: Settings,
        store: CompanionStore | None = None,
        library_store: LibraryStore | None = None,
    ):
        self.settings = settings
        self.store = store or CompanionStore()
        self.library_store = library_store or LibraryStore()
        self.sessions: dict[UUID, DeviceSession] = {}
        self.owner_manager = None

    def attach(
        self,
        device_id: str,
        session_id: UUID,
        audio_enabled: bool = False,
        profile: DeviceProfile | None = None,
    ) -> DeviceSession:
        session = DeviceSession(device_id, session_id, create_providers(self.settings.provider))
        session.profile = profile or DeviceProfile()
        if session.profile.kind == "body":
            session.battery_percent = session.charging = session.temperature_c = None
        session.audio_enabled = audio_enabled
        session.provider_mode = self.settings.provider.mode
        self.attach_companion(session)
        session.library = LibraryRuntime(
            self.library_store, device_id, session.providers, self.settings.library
        )
        session.agent = AgentHarness(
            session.providers,
            persona_prompt=lambda professional: session.companion.persona.prompt(
                companion_mood(session), session.companion.scene, professional
            ),
            output_budget=lambda: session.companion.persona.max_output_tokens,
            library=session.library,
            session_id=str(session_id),
            allow_external_memories=self.settings.library.allow_external_memories,
        )
        self.sessions[session_id] = session
        return session

    async def detach(self, session: DeviceSession):
        self.sessions.pop(session.session_id, None)
        session.closed.set()
        session.connected = False
        for task in (
            session.reply_task,
            session.reaction_task,
            session.capture_timer,
            session.library_task,
            session.cancel_timer,
        ):
            if task:
                task.cancel()
        await asyncio.gather(
            *(
                t
                for t in (
                    session.reply_task,
                    session.reaction_task,
                    session.capture_timer,
                    session.library_task,
                    session.cancel_timer,
                )
                if t
            ),
            return_exceptions=True,
        )
        session.pending_actions.clear()
        session.pending_cancels.clear()
        session.capture = None
        session.audio_output = None
        self.save_companion(session)

    async def close(self):
        for session in list(self.sessions.values()):
            await self.detach(session)
        self.store.close()
        self.library_store.close()

    async def cancel(self, session: DeviceSession, reason: str):
        turn = session.active_turn
        session.active_turn = None  # Invalidate before awaiting generator cleanup.
        if session.capture:
            session.emit(
                "audio_input_status",
                {"state": "ended", "reason": "cancel"},
                session.capture.event.turn_id,
            )
        session.capture = None
        session.audio_output = None
        if session.capture_timer and session.capture_timer is not asyncio.current_task():
            session.capture_timer.cancel()
            await asyncio.gather(session.capture_timer, return_exceptions=True)
        session.capture_timer = None
        if session.reply_task:
            session.reply_task.cancel()
            await asyncio.gather(session.reply_task, return_exceptions=True)
            session.reply_task = None
        if turn:
            session.emit("cancel", {"reason": reason}, turn)
        self.cancel_motion(session, reason)
        session.pending_actions.clear()
        session.touch_reacting = False
        session.expression = "neutral"

    async def handle(
        self, event: Uplink | AudioFrameEvent | CompanionTickEvent | DocumentImportEvent
    ):
        session = self.sessions.get(event.session_id)
        if not session or session.closed.is_set() or session.device_id != event.device_id:
            return  # Disconnected session events must never reach a replacement session.
        if event.type == "ping":
            session.emit("pong", {})
            return
        if event.type not in {"audio_frame", "audio_ack", "companion_tick"}:
            session.trace("dispatched", event)
        if await self.handle_body_event(session, event):
            return
        if (
            event.type == "text_input"
            or (event.type == "voice_input" and event.payload.state == "start")
        ) and not self._library_available(session, event):
            return
        if await self.handle_library_event(session, event):
            return
        if await self.handle_companion_event(session, event):
            return
        kind, data = event.type, event.payload
        if kind == "audio_frame":
            if not session.capture or session.active_turn != event.turn_id:
                return  # Late capture packets are discarded, never fed to a new ASR turn.
            try:
                endpoint = session.capture.feed(data)
                if endpoint:
                    await self._finish_capture(session, endpoint)
            except ValueError:
                session.error("invalid_audio", "音频顺序或长度不合法，本次录音已取消。", event)
                await self.cancel(session, "user")
                session.status()
            return
        if kind == "audio_ack":
            if session.audio_output and session.active_turn == event.turn_id:
                session.audio_output.acknowledge(data.sequence)
            return
        if kind == "playback_status":
            if session.active_turn == event.turn_id or event.turn_id in session.seen_turns:
                session.trace(f"playback_{data.state}", event)
            return
        if kind == "voice_input":
            if not session.providers.voice_available("input"):
                session.error("voice_not_configured", "当前未配置语音识别，请使用文字输入。", event)
                return
            if not session.audio_enabled or data.codec != "pcm_s16le" or data.sample_rate != 16000:
                session.error(
                    "unsupported_audio", "请协商 Mochi PCM 音频，使用 16 kHz 单声道。", event
                )
                return
            if data.state == "stop":
                if session.capture and session.active_turn == event.turn_id:
                    await self._finish_capture(session, "stop")
                return
            if session.safety_stop or not session.connected:
                session.error("device_unavailable", "设备处于安全停止或离线状态，请先恢复。", event)
                return
            if event.turn_id in session.seen_turns:
                session.error("reused_turn", "录音必须使用新的 Turn ID。", event)
                return
            if data.source == "fixture" and session.provider_mode != "mock":
                session.error("fixture_mock_only", "合成测试夹具仅在 Mock 模式启用。", event)
                return
            await self.cancel(session, "new_turn")
            if not self._library_available(session, event):
                return
            if session.pending_cancels:
                session.error(
                    "cancellation_pending", "等待设备确认停止后，请使用新轮次重试。", event
                )
                return
            session.companion.behavior.interacted()
            self._remember_turn(session, event.turn_id)
            session.active_turn, session.phase = event.turn_id, "LISTENING"
            session.expression = "curious"
            session.capture = VoiceCapture(event)
            session.emit(
                "audio_input_status", {"state": "listening", "reason": "start"}, event.turn_id
            )
            session.capture_timer = asyncio.create_task(self._capture_limit(session, event.turn_id))
            session.status()
            return
        if kind == "battery_status":
            session.battery_percent, session.charging = data.percent, data.charging
            if data.percent <= 20 and not data.charging and not session.battery_warning:
                session.battery_warning = True
                self.companion_notice(session, "low_battery")
            elif data.percent > 20:
                session.battery_warning = False
            self.process_motion(session)
        elif kind == "temperature_status":
            session.temperature_c = data.celsius
            # A normal temperature message does not silently clear a latched stop.
            if data.safety_stop or data.celsius >= SIMULATOR_TEMPERATURE_LIMIT_C:
                session.safety_stop = True
                await self.cancel(session, "safety")
        elif kind == "device_status":
            session.connected = data.connected
            if data.safety_stop:
                session.safety_stop = True
                await self.cancel(session, "safety")
            elif session.temperature_c < SIMULATOR_TEMPERATURE_LIMIT_C:
                session.safety_stop = False
            if not data.connected:
                await self.cancel(session, "user")
                self.companion_notice(session, "offline")
        elif kind == "interrupt":
            if session.active_turn != event.turn_id:
                session.error("stale_turn", "该轮对话已结束，未取消其他轮次。", event)
                return
            await self.cancel(session, data.reason)
            session.trace("cancelled", event)
        elif kind == "action_result":
            outcome = session.companion.orchestrator.acknowledge(
                data.command_id, event.turn_id, data.status
            )
            if outcome is False:
                session.error("unknown_action", "动作回执与当前会话不匹配。", event)
                return
            if outcome is not None:
                session.pending_actions.pop(data.command_id, None)
                session.trace(f"action_{data.status}", event)
                self.process_motion(session)
        elif kind in {"text_input", "touch", "action_request", "wakeup"}:
            if session.safety_stop or not session.connected:
                session.error("device_unavailable", "设备处于安全停止或离线状态，请先恢复。", event)
                session.status()
                return
            if kind == "text_input":
                if event.turn_id in session.seen_turns:
                    session.error("reused_turn", "请使用新的 Turn ID 发起对话。", event)
                    return
                self._remember_turn(session, event.turn_id)
                await self.cancel(session, "new_turn")
                if not self._library_available(session, event):
                    return
                if session.pending_cancels:
                    session.error(
                        "cancellation_pending", "等待设备确认停止后，请使用新轮次重试。", event
                    )
                    return
                session.companion.behavior.interacted()
                session.companion.emotion.text(data.text, route(data.text).value != "companion")
                self.save_companion(session)
                session.active_turn = event.turn_id
                session.phase = "THINKING"
                session.expression = "thinking"
                # Only task registration is inside the bus handler's short deadline.
                session.reply_task = asyncio.create_task(
                    self._reply(session, event, speak=data.speak and session.audio_enabled)
                )
            elif kind in {"touch", "wakeup"}:
                session.companion.behavior.interacted()
                session.companion.emotion.apply(
                    "touch" if kind == "touch" else "question",
                    data.strength if kind == "touch" else 0.5,
                )
                self.save_companion(session)
                session.touch_reacting = True
                session.expression = "smile" if kind == "touch" else "curious"
                session.trace("rule_reaction", event)
                if session.reaction_task:
                    session.reaction_task.cancel()
                session.reaction_task = asyncio.create_task(self._restore(session))
            elif kind == "action_request":
                if session.battery_percent is not None and session.battery_percent <= 10:
                    session.error("low_battery", "模拟电量低于或等于 10%，暂不执行动作。", event)
                    return
                session.companion.behavior.interacted()
                try:
                    self.request_motion(session, data, event.turn_id)
                except (ValueError, PermissionError):
                    session.error("action_queue_full", "动作队列已满或设备状态不允许。", event)
                    return
                session.trace("action_requested", event)
        else:
            session.error("not_available", "当前阶段尚未接入语音播放或识别链路。", event)
            return
        session.status()

    def _library_available(self, session, event):
        if session.closed.is_set():
            return False
        if self.owner_manager and session.device_id in self.owner_manager.busy:
            session.error("library_maintenance", "资料正在管理中，请稍后以新轮次重试。", event)
            return False
        return True

    async def _restore(self, session: DeviceSession):
        await asyncio.sleep(1.2)
        if not session.closed.is_set():
            session.touch_reacting = False
            session.expression = (
                ("smile" if session.phase == "SPEAKING" else "thinking")
                if session.active_turn
                else "neutral"
            )
            if session.safety_stop:
                session.expression = "neutral"
            session.status()

    def _remember_turn(self, session: DeviceSession, turn_id: UUID):
        session.seen_turns[turn_id] = True
        if len(session.seen_turns) > 256:
            session.seen_turns.popitem(last=False)

    async def _capture_limit(self, session: DeviceSession, turn_id: UUID):
        await asyncio.sleep(15)
        if session.capture and session.active_turn == turn_id:
            await self._finish_capture(session, "limit")

    async def _finish_capture(self, session: DeviceSession, reason: str):
        capture, session.capture = session.capture, None
        if not capture:
            return
        if session.capture_timer and session.capture_timer is not asyncio.current_task():
            session.capture_timer.cancel()
            await asyncio.gather(session.capture_timer, return_exceptions=True)
        session.capture_timer = None
        session.emit(
            "audio_input_status", {"state": "ended", "reason": reason}, capture.event.turn_id
        )
        if not capture.vad.has_speech:
            session.error("no_speech", "未检测到足够的有效声音，没有调用 ASR。", capture.event)
            session.active_turn = None
            session.expression = "neutral"
            session.status()
            return
        session.phase = "THINKING"
        session.expression = "thinking"
        session.reply_task = asyncio.create_task(self._transcribe(session, capture))
        session.status()

    async def _transcribe(self, session: DeviceSession, capture: VoiceCapture):
        started = perf_counter()
        event = capture.event

        async def audio():
            yield bytes(capture.pcm)

        with trace_scope(str(event.message_id)):
            try:
                session.trace("asr_started", event)
                result = await session.providers.transcribe(audio(), ASRRequest())
                session.asr_ms = round((perf_counter() - started) * 1000, 2)
                if session.active_turn != event.turn_id or session.closed.is_set():
                    return
                if not result.text.strip():
                    raise ValueError("Empty transcript")
                session.emit(
                    "transcript",
                    {"text": result.text, "source": "mock" if result.simulated else "api"},
                    event.turn_id,
                )
                session.companion.emotion.text(result.text, route(result.text).value != "companion")
                self.save_companion(session)
                text = UpText(
                    type="text_input",
                    device_id=event.device_id,
                    session_id=event.session_id,
                    turn_id=event.turn_id,
                    message_id=event.message_id,
                    payload={"text": result.text, "speak": True},
                )
                await self._reply(
                    session, text, speak=True, origin="voice", started=capture.started
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                session.error("asr_unavailable", "语音识别暂不可用，请改用文字输入。", event)
                if session.active_turn == event.turn_id:
                    session.active_turn = None
                    session.status()

    async def _reply(
        self,
        session: DeviceSession,
        event: UpText,
        *,
        speak: bool = False,
        origin: str = "text",
        started: float | None = None,
    ):
        speak = (
            speak
            and session.providers.voice_available("output")
            and bool(session.profile.capabilities.output_sample_rates)
        )
        started = perf_counter() if started is None else started
        session.first_token_ms = session.first_audio_ms = None
        if origin == "text":
            session.asr_ms = None
        session.last_intent = route(event.payload.text).value
        session.phase = "THINKING"
        fragments, sequence = [], 0
        source = (
            "local"
            if session.last_intent not in {"companion", "knowledge"}
            else ("mock" if session.provider_mode == "mock" else "api")
        )

        async def send_binary(data: bytes):
            if session.closed.is_set() or session.active_turn != event.turn_id:
                raise asyncio.CancelledError
            await asyncio.wait_for(session.outgoing.put(data), 3)

        async def on_text(chunk):
            nonlocal sequence
            if session.active_turn != event.turn_id or session.closed.is_set():
                raise asyncio.CancelledError
            if chunk.usage:
                session.estimated_input_tokens += chunk.usage.input_tokens
                session.estimated_output_tokens += chunk.usage.output_tokens
            if chunk.action:
                try:
                    self.request_motion(session, chunk.action, event.turn_id)
                except (ValueError, PermissionError):
                    session.error("action_unavailable", "当前设备能力或状态不允许该动作。", event)
                    chunk = chunk.model_copy(
                        update={"text": "当前设备暂不支持执行这个动作。", "action": None}
                    )
            if chunk.text:
                if session.first_token_ms is None:
                    session.first_token_ms = round((perf_counter() - started) * 1000, 2)
                fragments.append(chunk.text)
                session.emit(
                    "text_delta",
                    {"text": chunk.text, "sequence": sequence, "source": source},
                    event.turn_id,
                )
                sequence += 1
            return chunk

        async def on_audio(chunk):
            if chunk.sample_rate not in session.profile.capabilities.output_sample_rates:
                raise ValueError("Unsupported playback rate")
            if session.audio_output is None:
                session.audio_output = AudioOutput(
                    event.turn_id,
                    send_binary,
                    max_frame_bytes=session.profile.capabilities.max_pcm_bytes,
                )
                session.emit(
                    "speech_audio",
                    {"state": "start", "codec": "pcm_s16le", "sample_rate": chunk.sample_rate},
                    event.turn_id,
                )
                session.phase = "SPEAKING"
                session.first_audio_ms = round((perf_counter() - started) * 1000, 2)
                session.status()
            await session.audio_output.push(chunk)

        async def audio_failed():
            rate = session.audio_output.sample_rate if session.audio_output else 16000
            session.emit(
                "speech_audio",
                {"state": "cancelled", "codec": "pcm_s16le", "sample_rate": rate or 16000},
                event.turn_id,
            )
            session.audio_output = None
            session.phase = "THINKING"
            session.error("tts_unavailable", "语音暂不可用，文字回复将继续显示。", event)
            session.trace("tts_fallback", event)
            session.status()

        with trace_scope(str(event.message_id)):
            try:
                async with asyncio.timeout(self.settings.turn_timeout_s):
                    session.trace("agent_routed_" + session.last_intent, event)
                    if source != "local":
                        session.trace("provider_started", event)
                    await run_pipeline(
                        session.agent.stream(AgentInput(text=event.payload.text, origin=origin)),
                        session.providers,
                        on_text,
                        on_audio if speak else None,
                        audio_failed,
                        voice_style=present(
                            session, "", source, session.last_intent != "companion"
                        ).voice_style,
                    )
                    output = session.audio_output
                    if output:
                        session.emit(
                            "speech_audio",
                            {
                                "state": "stop",
                                "codec": "pcm_s16le",
                                "sample_rate": output.sample_rate or 16000,
                            },
                            event.turn_id,
                        )
                        try:
                            await output.finish()
                        except TimeoutError:
                            await audio_failed()
                    if session.active_turn != event.turn_id or session.closed.is_set():
                        return
                    text = "".join(fragments)
                    session.last_response_ms = round((perf_counter() - started) * 1000, 2)
                    plan = present(session, text, source, session.last_intent != "companion")
                    session.agent.commit(event.payload.text, text, str(event.turn_id))
                    session.emit("behavior_plan", plan.model_dump(mode="json"), event.turn_id)
                    session.trace("response_sent", event)
            except asyncio.CancelledError:
                raise
            except Exception:
                if session.audio_output:
                    session.emit(
                        "speech_audio",
                        {
                            "state": "cancelled",
                            "codec": "pcm_s16le",
                            "sample_rate": session.audio_output.sample_rate or 16000,
                        },
                        event.turn_id,
                    )
                    session.audio_output = None
                session.error("provider_unavailable", "服务暂时不可用，请重试或改用文字。", event)
                session.expression = "neutral"
                session.trace("provider_failed", event)
            finally:
                if session.active_turn == event.turn_id:
                    session.audio_output = None
                    session.active_turn = None
                    session.status()
