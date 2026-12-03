import math

from pydantic import BaseModel, ConfigDict, Field


class EmotionState(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)
    valence: float = Field(default=0.2, ge=-1, le=1)
    arousal: float = Field(default=0.35, ge=0, le=1)
    affinity: float = Field(default=0.1, ge=0, le=1)
    energy: float = Field(default=0.7, ge=0, le=1)
    curiosity: float = Field(default=0.55, ge=0, le=1)
    interactions: int = Field(default=0, ge=0)


class EmotionEngine:
    def __init__(self, state: EmotionState | None = None):
        self.state = state or EmotionState()
        self.cue = "calm"
        self.cue_seconds = 0.0

    def advance(self, seconds: float, resting: bool = False):
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Elapsed time must be finite and nonnegative")
        baseline = EmotionState().model_dump()
        if resting:
            baseline.update(energy=0.9, arousal=0.15)
        values = self.state.model_dump()
        for key in ("valence", "arousal", "affinity", "energy", "curiosity"):
            tau = 604800 if key == "affinity" else (1800 if key == "energy" else 600)
            values[key] = baseline[key] + (values[key] - baseline[key]) * math.exp(-seconds / tau)
        self.state = EmotionState.model_validate(values)
        self.cue_seconds = max(0, self.cue_seconds - seconds)
        if not self.cue_seconds:
            self.cue = "calm"

    def apply(self, signal: str, strength: float = 1):
        if not math.isfinite(strength) or not 0 <= strength <= 1:
            raise ValueError("Signal strength must be between zero and one")
        deltas = {
            "touch": {"valence": 0.1, "arousal": 0.04, "affinity": 0.015, "energy": -0.01},
            "positive": {"valence": 0.1, "arousal": 0.06, "affinity": 0.01},
            "soothing": {"valence": -0.03, "arousal": -0.08, "affinity": 0.01},
            "question": {"curiosity": 0.1, "arousal": 0.03, "energy": -0.02},
            "surprise": {"valence": 0.08, "arousal": 0.12, "curiosity": 0.05},
            "feedback_positive": {"valence": 0.1, "affinity": 0.015},
            "feedback_negative": {"valence": -0.08, "arousal": -0.05},
            "voice_calm": {"arousal": -0.08},
            "voice_excited": {"arousal": 0.1, "valence": 0.06},
            "voice_low": {"arousal": -0.06, "energy": -0.03},
            "conversation": {"affinity": 0.005, "energy": -0.02},
        }
        if signal not in deltas:
            raise ValueError("Unknown simulated emotion signal")
        values = self.state.model_dump()
        for key, delta in deltas[signal].items():
            # Per-event limits apply even if future rules provide a larger delta.
            delta = max(-0.12, min(0.12, delta * strength))
            values[key] = max(-1 if key == "valence" else 0, min(1, values[key] + delta))
        values["interactions"] += 1
        self.state = EmotionState.model_validate(values)
        self.cue, self.cue_seconds = signal, 15

    def text(self, text: str, professional: bool = False):
        if professional:
            self.apply("question")
        elif any(
            word in text
            for word in ("难过", "焦虑", "累了", "伤心", "不开心", "不喜欢", "生气", "压力")
        ):
            self.apply("soothing")
        elif any(word in text for word in ("惊喜", "哇", "太棒")):
            self.apply("surprise")
        elif any(word in text for word in ("开心", "谢谢", "喜欢", "做得好")):
            self.apply("positive")
        else:
            self.apply("conversation")

    def mood(self, activity: str = "IDLE") -> str:
        s = self.state
        if activity == "THINKING":
            return "thinking"
        if activity == "LISTENING":
            return "curious"
        if self.cue in {"soothing", "voice_low", "feedback_negative"}:
            return "gentle"
        if s.energy < 0.25:
            return "sleepy"
        if self.cue == "surprise":
            return "surprised"
        if s.affinity >= 0.7 and s.valence >= 0.45:
            return "playful"
        if (
            self.cue in {"touch", "positive", "feedback_positive", "voice_excited"}
            or s.valence >= 0.45
        ):
            return "happy"
        if s.curiosity >= 0.7:
            return "curious"
        return "calm"
