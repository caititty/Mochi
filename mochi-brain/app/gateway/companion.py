"""Integration of independent companion engines with the normal device event chain."""

import time
from datetime import datetime
from typing import TYPE_CHECKING
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.behavior.engine import BehaviorContext
from app.behavior.runtime import CompanionRuntime
from app.gateway.device_policy import adjust_action, expression_name, motion_block_reason
from app.gateway.messages import Action, BehaviorPlan, CompanionView
from app.orchestrator.engine import EXPRESSION, DeviceGate, presentation
from app.persona.engine import CompanionPreferences

if TYPE_CHECKING:
    from app.gateway.session import DeviceSession


def behavior_context(session: "DeviceSession") -> BehaviorContext:
    return BehaviorContext(
        connected=session.connected,
        safety_stop=session.safety_stop,
        battery_percent=session.battery_percent,
        charging=session.charging,
        active=session.active_turn is not None,
        activity=session.phase,
        touched=session.touch_reacting,
        scene=session.companion.scene,
        hour=datetime.now(ZoneInfo("Asia/Shanghai")).hour,
    )


def device_gate(session: "DeviceSession") -> DeviceGate:
    profile, context = session.companion, behavior_context(session)
    night = profile.preferences.night_rest and (context.hour >= 22 or context.hour < 8)
    return DeviceGate(
        session.connected,
        session.safety_stop or motion_block_reason(session) is not None,
        session.battery_percent,
        profile.preferences.autonomous
        and not profile.preferences.do_not_disturb
        and not context.active
        and not night
        and profile.scene not in {"quiet", "rest"},
    )


def companion_mood(session: "DeviceSession") -> str:
    profile = session.companion
    state = profile.behavior.refresh(behavior_context(session), profile.preferences)
    if state in {"SAFETY_STOP", "OFFLINE"}:
        return "calm"
    if state == "SLEEPING":
        return "sleepy"
    if session.active_turn and session.phase == "SPEAKING" and session.last_intent != "companion":
        return "calm"
    mood = profile.emotion.mood(session.phase if session.active_turn else "IDLE")
    return "happy" if mood == "playful" and profile.persona.config.playfulness < 0.2 else mood


def companion_view(session: "DeviceSession") -> CompanionView:
    profile = session.companion
    mood = companion_mood(session)
    session.expression = expression_name(session, EXPRESSION[mood])
    history = profile.orchestrator.history
    return CompanionView(
        emotion=profile.emotion.state,
        mood=mood,
        persona=profile.persona.config,
        persona_defaults=profile.persona.defaults,
        preferences=profile.preferences,
        scene=profile.scene,
        queued_actions=len(profile.orchestrator.queue),
        active_action=profile.orchestrator.active.action.name
        if profile.orchestrator.active
        else None,
        last_action_result=history[-1].status if history else None,
        last_notice=profile.last_notice,
    )


def present(session: "DeviceSession", text: str, source: str, professional: bool = False):
    profile = session.companion
    mood = profile.emotion.mood("IDLE")
    intensity = 0.3 + 0.4 * profile.emotion.state.arousal + 0.2 * profile.persona.config.liveliness
    capabilities = getattr(session.providers.tts, "capabilities", None)
    styles = capabilities.styles if capabilities else ("neutral",)
    base = BehaviorPlan(
        text=text, emotion=mood, expression={"name": EXPRESSION[mood]}, source=source
    )
    plan = presentation(base, mood, intensity, styles, professional)
    return plan.model_copy(
        update={
            "expression": plan.expression.model_copy(
                update={"name": expression_name(session, plan.expression.name)}
            )
        }
    )


NOTICES = {
    "boot": "麻薯上线啦，有需要时叫我就好。",
    "greeting": "想一起聊聊，或者安静待一会儿吗？按你的节奏来。",
    "quiet": "我在这里，安静陪你一会儿。",
    "study": "学习一段时间了，可以看看远处、活动一下。你也可以稍后再休息。",
    "rest": "进入安静休息状态；需要时仍然可以叫我。",
    "low_battery": "模拟电量偏低，请关注设备电量；低于或等于 10% 会暂停动作。",
    "offline": "设备状态已标为离线，恢复连接后可继续。",
}


class CompanionCoordinator:
    def attach_companion(self, session: "DeviceSession"):
        stored = self.store.load(session.device_id)
        if stored:
            emotion, persona, prefs, updated = stored
            profile = CompanionRuntime.create(self.settings.persona, emotion, persona, prefs)
            profile.emotion.advance(max(0, min(604800, time.time() - updated)))
        else:
            profile = CompanionRuntime.create(self.settings.persona)
        session.companion = profile
        self.save_companion(session)
        if device_gate(session).autonomous_allowed and profile.scene == "normal":
            self.companion_notice(session, "boot")

    def save_companion(self, session: "DeviceSession"):
        profile = session.companion
        self.store.save(
            session.device_id,
            profile.emotion.state,
            profile.persona.config,
            profile.preferences,
            time.time(),
        )
        profile.last_saved = profile.elapsed

    def companion_notice(self, session: "DeviceSession", kind: str):
        session.companion.last_notice = NOTICES[kind]
        session.emit("companion_notice", {"kind": kind, "text": NOTICES[kind]})

    def motion_outcomes(self, session: "DeviceSession", outcomes, reason="user"):
        for outcome in outcomes:
            motion = outcome.motion
            session.pending_actions.pop(motion.command_id, None)
            if outcome.sent:
                session.emit(
                    "cancel",
                    {"reason": reason, "scope": "action", "command_id": motion.command_id},
                    motion.turn_id,
                )
            session.emit(
                "trace",
                {"stage": "action_" + outcome.status, "event_id": motion.command_id},
                motion.turn_id,
            )

    def cancel_motion(self, session: "DeviceSession", reason="user"):
        self.motion_outcomes(session, session.companion.orchestrator.cancel_all(), reason)

    def process_motion(self, session: "DeviceSession"):
        profile = session.companion
        motions, outcomes = profile.orchestrator.poll(profile.elapsed, device_gate(session))
        self.motion_outcomes(session, outcomes, "safety" if session.safety_stop else "user")
        if motions and session.pending_cancels:
            self.cancel_motion(session, "user")
            return
        for motion in motions:
            session.emit(
                "action", motion.action.model_dump(), motion.turn_id, message_id=motion.command_id
            )
            session.pending_actions[motion.command_id] = motion.turn_id
            session.emit(
                "trace",
                {"stage": "action_dispatched", "event_id": motion.command_id},
                motion.turn_id,
            )

    def request_motion(self, session: "DeviceSession", action: Action, turn_id, autonomous=False):
        profile = session.companion
        request = profile.orchestrator.submit(
            adjust_action(session, action),
            turn_id,
            profile.elapsed,
            device_gate(session),
            autonomous,
        )
        self.process_motion(session)
        return request

    def tick_companion(self, session: "DeviceSession", seconds: float):
        profile = session.companion
        decision = profile.advance(seconds, behavior_context(session))
        self.process_motion(session)
        if decision:
            if decision != "blink":
                self.companion_notice(session, decision)
            if decision in {"greeting", "blink"} and device_gate(session).autonomous_allowed:
                try:
                    self.request_motion(
                        session,
                        Action(name="blink_request", duration_ms=300),
                        uuid4(),
                        autonomous=True,
                    )
                except (ValueError, PermissionError):
                    pass
        if profile.elapsed - profile.last_saved >= 30:
            self.save_companion(session)
        session.status()

    async def handle_companion_event(self, session: "DeviceSession", event) -> bool:
        profile, kind = session.companion, event.type
        if kind == "persona_update":
            profile.persona.update(event.payload)
        elif kind == "persona_reset":
            profile.persona.reset()
        elif kind == "companion_settings":
            profile.preferences = CompanionPreferences.model_validate(
                {
                    **profile.preferences.model_dump(),
                    **event.payload.model_dump(exclude_none=True),
                }
            )
            self.process_motion(session)  # Immediately stop autonomous motion when DND is enabled.
        elif kind == "scene_update":
            profile.scene = event.payload.name
            profile.behavior.since_study = 0
            profile.last_notice = None
            self.process_motion(session)
        elif kind == "interaction_feedback":
            profile.emotion.apply(event.payload.signal)
            profile.behavior.interacted()
        elif kind in {"idle_advance", "companion_tick"}:
            if kind == "idle_advance" and (session.active_turn or session.pending_actions):
                session.error("device_busy", "请等待当前对话和动作结束后再模拟空闲。", event)
                return True
            self.tick_companion(session, event.payload.seconds)
            if kind == "idle_advance":
                self.save_companion(session)
            return True
        else:
            return False
        self.save_companion(session)
        session.status()
        return True
