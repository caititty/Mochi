from dataclasses import dataclass

from app.behavior.engine import BehaviorContext, BehaviorEngine
from app.emotion.engine import EmotionEngine, EmotionState
from app.orchestrator.engine import Orchestrator
from app.persona.engine import CompanionPreferences, PersonaConfig, PersonaEngine


@dataclass
class CompanionRuntime:
    emotion: EmotionEngine
    persona: PersonaEngine
    preferences: CompanionPreferences
    behavior: BehaviorEngine
    orchestrator: Orchestrator
    scene: str = "normal"
    elapsed: float = 0
    last_saved: float = 0
    last_notice: str | None = None

    @classmethod
    def create(
        cls,
        defaults: PersonaConfig,
        state: EmotionState | None = None,
        persona: PersonaConfig | None = None,
        prefs: CompanionPreferences | None = None,
    ):
        return cls(
            EmotionEngine(state),
            PersonaEngine(defaults, persona),
            prefs or CompanionPreferences(),
            BehaviorEngine(),
            Orchestrator(),
        )

    def advance(self, seconds: float, context: BehaviorContext) -> str | None:
        decision = self.behavior.advance(seconds, context, self.preferences, self.persona.config)
        self.elapsed += seconds
        self.emotion.advance(seconds, self.behavior.state == "SLEEPING")
        return decision
