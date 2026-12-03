import heapq
from collections import deque
from dataclasses import dataclass
from uuid import UUID, uuid4

from app.gateway.messages import Action, BehaviorPlan


@dataclass(frozen=True)
class DeviceGate:
    connected: bool = True
    safety_stop: bool = False
    battery_percent: float | None = 80
    autonomous_allowed: bool = True

    @property
    def motion_allowed(self) -> bool:
        return (
            self.connected
            and not self.safety_stop
            and self.battery_percent is not None
            and self.battery_percent > 10
        )


@dataclass
class Motion:
    command_id: UUID
    turn_id: UUID
    action: Action
    autonomous: bool
    queued_until: float
    deadline: float | None = None


@dataclass(frozen=True)
class Outcome:
    motion: Motion
    status: str
    sent: bool


class Orchestrator:
    def __init__(self):
        self.queue: list[tuple[int, int, Motion]] = []
        self.active: Motion | None = None
        self.history: deque[Outcome] = deque(maxlen=32)
        self.sequence = 0

    def submit(
        self, action: Action, turn_id: UUID, now: float, gate: DeviceGate, autonomous: bool = False
    ) -> Motion:
        # Revalidate even for callers holding an object built with model_construct/copy.
        action = Action.model_validate(action.model_dump())
        if not gate.motion_allowed or (autonomous and not gate.autonomous_allowed):
            raise PermissionError("Device gate rejected behavior")
        if len(self.queue) >= 8:
            raise ValueError("Behavior queue is full")
        motion = Motion(uuid4(), turn_id, action, autonomous, now + 10)
        self.sequence += 1
        heapq.heappush(self.queue, (-10 if autonomous else -50, self.sequence, motion))
        return motion

    def _record(self, motion: Motion, status: str, sent: bool) -> Outcome:
        outcome = Outcome(motion, status, sent)
        self.history.append(outcome)
        return outcome

    def cancel_all(self, status: str = "cancelled") -> list[Outcome]:
        results = []
        if self.active:
            results.append(self._record(self.active, status, True))
            self.active = None
        while self.queue:
            results.append(self._record(heapq.heappop(self.queue)[2], status, False))
        return results

    def poll(self, now: float, gate: DeviceGate) -> tuple[list[Motion], list[Outcome]]:
        outcomes = []
        if not gate.motion_allowed:
            return [], self.cancel_all()
        if self.active and (
            self.active.deadline <= now or (self.active.autonomous and not gate.autonomous_allowed)
        ):
            outcomes.append(
                self._record(
                    self.active, "timeout" if self.active.deadline <= now else "cancelled", True
                )
            )
            self.active = None
        if (
            self.active
            and self.active.autonomous
            and any(priority == -50 for priority, _, _ in self.queue)
        ):
            outcomes.append(self._record(self.active, "cancelled", True))
            self.active = None
        valid = []
        for item in self.queue:
            motion = item[2]
            if motion.queued_until <= now or (motion.autonomous and not gate.autonomous_allowed):
                outcomes.append(
                    self._record(
                        motion, "timeout" if motion.queued_until <= now else "cancelled", False
                    )
                )
            else:
                valid.append(item)
        self.queue = valid
        heapq.heapify(self.queue)
        if not self.active and self.queue:
            self.active = heapq.heappop(self.queue)[2]
            self.active.deadline = now + self.active.action.duration_ms / 1000 + 1.5
            return [self.active], outcomes
        return [], outcomes

    def acknowledge(self, command_id: UUID, turn_id: UUID, status: str):
        if status not in {"completed", "cancelled", "rejected", "timeout"}:
            raise ValueError("Invalid action result")
        if self.active and self.active.command_id == command_id and self.active.turn_id == turn_id:
            return self._record_motion_completion(status)
        if any(
            o.motion.command_id == command_id and o.motion.turn_id == turn_id for o in self.history
        ):
            return None  # Late/duplicate known result cannot execute or reinforce an action again.
        return False

    def _record_motion_completion(self, status: str) -> Outcome:
        motion, self.active = self.active, None
        return self._record(motion, status, True)


EXPRESSION = {
    "happy": "smile",
    "curious": "curious",
    "surprised": "surprised",
    "calm": "neutral",
    "gentle": "gentle",
    "playful": "playful",
    "thinking": "thinking",
    "sleepy": "sleepy",
}


def presentation(
    plan: BehaviorPlan,
    mood: str,
    intensity: float,
    supported_styles: tuple[str, ...],
    professional: bool = False,
) -> BehaviorPlan:
    if professional:
        mood = "calm"
    desired = (
        "neutral"
        if professional
        else ("cheerful" if mood in {"happy", "playful", "surprised"} else "soft")
    )
    style = desired if desired in supported_styles else "neutral"
    return BehaviorPlan.model_validate(
        {
            **plan.model_dump(),
            "emotion": mood,
            "intensity": max(0, min(1, intensity)),
            "voice_style": style,
            "expression": {"name": EXPRESSION[mood], "intensity": max(0, min(1, intensity))},
        }
    )
