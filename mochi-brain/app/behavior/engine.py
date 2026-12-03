import math
import random
from dataclasses import dataclass
from enum import StrEnum

from app.persona.engine import CompanionPreferences, PersonaConfig


class BehaviorState(StrEnum):
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    THINKING = "THINKING"
    SPEAKING = "SPEAKING"
    TOUCH_REACTION = "TOUCH_REACTION"
    SLEEPING = "SLEEPING"
    OFFLINE = "OFFLINE"
    LOW_BATTERY = "LOW_BATTERY"
    CHARGING = "CHARGING"
    SAFETY_STOP = "SAFETY_STOP"


@dataclass(frozen=True)
class BehaviorContext:
    connected: bool = True
    safety_stop: bool = False
    battery_percent: float | None = 80
    charging: bool | None = False
    active: bool = False
    activity: str = "THINKING"
    touched: bool = False
    scene: str = "normal"
    hour: int = 12


class BehaviorEngine:
    def __init__(self, rng: random.Random | None = None):
        self.state = BehaviorState.IDLE
        self.idle_seconds = 0.0
        self.since_initiative = 0.0
        self.since_study = 0.0
        self.quiet_sent = False
        self.sleep_notice_sent = False
        self.rng = rng or random.Random()
        self.since_blink = 0.0
        self.next_blink = self.rng.uniform(180, 360)

    def interacted(self):
        self.idle_seconds = 0
        self.quiet_sent = False

    def refresh(self, context: BehaviorContext, prefs: CompanionPreferences) -> BehaviorState:
        # Priority guards cannot be overridden by mood, personality, scene or model output.
        if context.safety_stop:
            target = BehaviorState.SAFETY_STOP
        elif not context.connected:
            target = BehaviorState.OFFLINE
        elif (
            context.battery_percent is not None
            and context.battery_percent <= 10
            and not context.charging
        ):
            target = BehaviorState.LOW_BATTERY
        elif context.active:
            target = BehaviorState(context.activity)
            if target not in {
                BehaviorState.LISTENING,
                BehaviorState.THINKING,
                BehaviorState.SPEAKING,
            }:
                raise ValueError("Invalid active-dialogue phase")
        elif context.touched:
            target = BehaviorState.TOUCH_REACTION
        elif context.charging:
            target = BehaviorState.CHARGING
        elif context.scene == "rest" or (
            prefs.night_rest
            and (context.hour >= 22 or context.hour < 8)
            and self.idle_seconds >= 90
        ):
            target = BehaviorState.SLEEPING
        elif context.battery_percent is not None and context.battery_percent <= 20:
            target = BehaviorState.LOW_BATTERY
        else:
            target = BehaviorState.IDLE
        self.state = target
        if target != BehaviorState.SLEEPING:
            self.sleep_notice_sent = False
        return target

    def advance(
        self,
        seconds: float,
        context: BehaviorContext,
        prefs: CompanionPreferences,
        persona: PersonaConfig,
    ) -> str | None:
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Time cannot run backwards")
        self.idle_seconds = 0 if context.active or context.touched else self.idle_seconds + seconds
        self.since_initiative += seconds
        self.since_study += seconds
        self.since_blink += seconds
        state = self.refresh(context, prefs)
        if not prefs.autonomous or prefs.do_not_disturb or context.active or context.touched:
            return None
        if state in {BehaviorState.SAFETY_STOP, BehaviorState.OFFLINE, BehaviorState.LOW_BATTERY}:
            return None
        if prefs.night_rest and (context.hour >= 22 or context.hour < 8):
            return None
        if state == BehaviorState.SLEEPING:
            if not self.sleep_notice_sent:
                self.sleep_notice_sent = True
                return "rest"
            return None
        if context.scene == "quiet":
            return None
        if context.scene == "study" and prefs.study_interval_minutes:
            if (
                self.since_study >= prefs.study_interval_minutes * 60
                and self.since_initiative >= 60
            ):
                self.since_study = self.since_initiative = 0
                return "study"
        if context.scene == "study":
            return None
        interval = max(180, 900 * (1 - persona.initiative))
        if (
            persona.initiative > 0
            and self.idle_seconds >= interval
            and self.since_initiative >= interval
        ):
            self.since_initiative = 0
            return "greeting"
        if persona.initiative > 0 and self.idle_seconds >= 60 and not self.quiet_sent:
            self.quiet_sent = True
            return "quiet"
        if persona.initiative > 0 and self.since_blink >= self.next_blink:
            self.since_blink = 0
            self.next_blink = self.rng.uniform(180, 360)
            return "blink"
        return None
