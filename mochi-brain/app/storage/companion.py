import sqlite3
from pathlib import Path

from app.emotion.engine import EmotionState
from app.persona.engine import CompanionPreferences, PersonaConfig


class CompanionStore:
    def __init__(self, path: Path | str = ":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.execute("""CREATE TABLE IF NOT EXISTS companion_profiles (
            device_id TEXT PRIMARY KEY, version INTEGER NOT NULL,
            emotion TEXT NOT NULL, persona TEXT NOT NULL, preferences TEXT NOT NULL,
            updated_at REAL NOT NULL)""")
        self.connection.commit()

    def load(self, device_id: str):
        row = self.connection.execute(
            "SELECT version, emotion, persona, preferences, updated_at FROM companion_profiles "
            "WHERE device_id=?",
            (device_id,),
        ).fetchone()
        if row is None:
            return None
        if row[0] != 1:
            raise ValueError("Unsupported companion state version")
        # Corruption is an error, never silently replace the user's saved configuration.
        return (
            EmotionState.model_validate_json(row[1]),
            PersonaConfig.model_validate_json(row[2]),
            CompanionPreferences.model_validate_json(row[3]),
            row[4],
        )

    def save(
        self,
        device_id: str,
        emotion: EmotionState,
        persona: PersonaConfig,
        preferences: CompanionPreferences,
        updated_at: float,
    ):
        with self.connection:
            self.connection.execute(
                """INSERT INTO companion_profiles VALUES (?,1,?,?,?,?)
                ON CONFLICT(device_id) DO UPDATE SET emotion=excluded.emotion,
                persona=excluded.persona, preferences=excluded.preferences,
                updated_at=excluded.updated_at""",
                (
                    device_id,
                    emotion.model_dump_json(),
                    persona.model_dump_json(),
                    preferences.model_dump_json(),
                    updated_at,
                ),
            )

    def close(self):
        self.connection.close()
