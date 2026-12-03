"""Independent emotion, persona, scheduling, arbitration and durable-profile contracts."""

import math
import random
from dataclasses import replace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.agent.harness import SYSTEM_PROMPT, AgentHarness, AgentInput
from app.behavior.engine import BehaviorContext, BehaviorEngine
from app.behavior.runtime import CompanionRuntime
from app.config import ProviderSettings
from app.emotion.engine import EmotionEngine, EmotionState
from app.gateway.messages import Action, BehaviorPlan, CancelTarget
from app.orchestrator.engine import DeviceGate, Orchestrator, presentation
from app.persona.engine import CompanionPreferences, PersonaConfig, PersonaEngine
from app.providers.registry import create_mock_providers
from app.storage.companion import CompanionStore


@pytest.mark.parametrize(
    "signal",
    [
        "touch",
        "positive",
        "soothing",
        "question",
        "surprise",
        "feedback_positive",
        "feedback_negative",
        "voice_calm",
        "voice_excited",
        "voice_low",
    ],
)
def test_emotion_bounded_repeated_inputs(signal):
    engine = EmotionEngine()
    for _ in range(200):
        previous = engine.state.model_dump()
        engine.apply(signal)
        for key in ("valence", "arousal", "affinity", "energy", "curiosity"):
            value = getattr(engine.state, key)
            assert (-1 if key == "valence" else 0) <= value <= 1
            assert abs(value - previous[key]) <= 0.12000001
    assert engine.state.interactions == 200


@pytest.mark.parametrize("seconds", [-1, math.inf, math.nan])
def test_invalid_clock_is_atomic(seconds):
    runtime = CompanionRuntime.create(PersonaConfig())
    with pytest.raises(ValueError):
        runtime.advance(seconds, BehaviorContext())
    assert runtime.elapsed == 0 and runtime.emotion.state == EmotionState()


def test_decay_is_time_consistent_and_affinity_is_slower():
    original = EmotionState(valence=0.9, arousal=0.9, affinity=0.8, energy=0.2, curiosity=0.9)
    whole, split = EmotionEngine(original), EmotionEngine(original)
    whole.advance(600)
    for _ in range(60):
        split.advance(10)
    for key in ("valence", "arousal", "affinity", "energy", "curiosity"):
        assert getattr(whole.state, key) == pytest.approx(getattr(split.state, key))
    assert 0.2 < whole.state.valence < 0.9
    assert whole.state.affinity > 0.79
    whole.advance(1e9)
    assert whole.state == EmotionState()


@pytest.mark.parametrize(
    ("text", "professional", "mood"),
    [
        ("今天不开心，压力很大", False, "gentle"),
        ("哇，惊喜", False, "surprised"),
        ("开心！", False, "happy"),
        ("为什么天空是蓝色", True, "calm"),
    ],
)
def test_text_cues_and_transient_priority(text, professional, mood):
    engine = EmotionEngine()
    engine.text(text, professional)
    assert engine.mood() == mood
    assert engine.mood("THINKING") == "thinking"
    assert engine.mood("LISTENING") == "curious"
    engine.advance(16)
    assert engine.cue == "calm"


def test_discrete_emotions_cover_long_lived_states():
    assert EmotionEngine(EmotionState(energy=0.1)).mood() == "sleepy"
    assert EmotionEngine(EmotionState(affinity=0.9, valence=0.8)).mood() == "playful"
    assert EmotionEngine(EmotionState(curiosity=0.9)).mood() == "curious"
    engine = EmotionEngine()
    engine.apply("touch")
    assert engine.mood() == "happy"


@pytest.mark.parametrize("value", [-0.01, 1.01, math.nan, math.inf])
def test_persona_rejects_invalid_values(value):
    with pytest.raises(ValidationError):
        PersonaConfig(warmth=value)


def test_persona_reset_uses_configured_defaults_and_professional_invariants():
    defaults = PersonaConfig(warmth=0.55, response_length="short")
    engine = PersonaEngine(defaults)
    engine.update(PersonaConfig(playfulness=1, response_length="detailed"))
    assert engine.max_output_tokens == 512
    prompt = engine.prompt("playful", "rest", True)
    assert "专业问答" in prompt and "不修改事实" in prompt and "不添加撒娇" in prompt
    engine.reset()
    assert engine.config == defaults and engine.max_output_tokens == 128


async def test_agent_injects_persona_and_output_budget_without_rewriting_facts():
    providers = create_mock_providers(ProviderSettings())
    persona = PersonaEngine(PersonaConfig(response_length="short", playfulness=1))
    harness = AgentHarness(
        providers,
        persona_prompt=lambda professional: persona.prompt("playful", "normal", professional),
        output_budget=lambda: persona.max_output_tokens,
    )
    captured = []
    original = providers.llm.stream

    async def inspect(request):
        captured.append(request)
        async for chunk in original(request):
            yield chunk

    providers.llm.stream = inspect
    chunks = [chunk async for chunk in harness.stream(AgentInput(text="为什么水会结冰？"))]
    assert chunks[-1].final
    assert captured[0].max_output_tokens == 128
    assert captured[0].messages[0].content.startswith(SYSTEM_PROMPT)
    assert "此轮为专业问答" in captured[0].messages[0].content
    plan = BehaviorPlan(
        text="水的凝固点取决于压力和成分。",
        source="local",
        emotion="calm",
        expression={"name": "neutral"},
    )
    decorated = presentation(plan, "playful", 0.8, ("neutral", "cheerful"), True)
    assert decorated.text == plan.text and decorated.voice_style == "neutral"
    assert decorated.emotion == "calm" and decorated.expression.name == "neutral"
    assert presentation(plan, "happy", 0.5, ("neutral",)).voice_style == "neutral"


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"safety_stop": True, "connected": False, "active": True}, "SAFETY_STOP"),
        ({"connected": False, "battery_percent": 0}, "OFFLINE"),
        ({"battery_percent": 5, "active": True}, "LOW_BATTERY"),
        ({"active": True, "activity": "LISTENING", "touched": True}, "LISTENING"),
        ({"active": True, "activity": "SPEAKING", "scene": "rest"}, "SPEAKING"),
        ({"touched": True, "charging": True}, "TOUCH_REACTION"),
        ({"charging": True, "scene": "rest"}, "CHARGING"),
        ({"scene": "rest"}, "SLEEPING"),
        ({"battery_percent": 18}, "LOW_BATTERY"),
        ({}, "IDLE"),
    ],
)
def test_state_machine_priority(changes, expected):
    assert BehaviorEngine().refresh(BehaviorContext(**changes), CompanionPreferences()) == expected


def test_scheduler_cooldowns_dnd_night_study_and_random_blink():
    engine, prefs, persona = (
        BehaviorEngine(random.Random(1)),
        CompanionPreferences(),
        PersonaConfig(),
    )
    assert engine.advance(60, BehaviorContext(), prefs, persona) == "quiet"
    assert engine.advance(1, BehaviorContext(), prefs, persona) is None
    assert engine.advance(300, BehaviorContext(), prefs, persona) == "blink"
    assert engine.advance(1, BehaviorContext(), prefs, persona) is None
    assert engine.advance(400, BehaviorContext(), prefs, persona) == "greeting"
    assert (
        engine.advance(900, BehaviorContext(), replace_prefs(do_not_disturb=True), persona) is None
    )
    assert engine.advance(900, BehaviorContext(hour=23), prefs, persona) is None
    assert engine.state == "SLEEPING"
    assert engine.advance(1, BehaviorContext(hour=23, active=True), prefs, persona) is None
    assert engine.state == "THINKING"
    study = BehaviorEngine()
    ctx = BehaviorContext(scene="study")
    prefs = replace_prefs(study_interval_minutes=1)
    assert study.advance(59, ctx, prefs, persona) is None
    study.interacted()  # Conversation does not indefinitely postpone an explicit study timer.
    assert study.advance(1, ctx, prefs, persona) == "study"
    assert study.advance(1, ctx, prefs, persona) is None
    assert study.advance(900, replace(ctx, scene="quiet"), prefs, persona) is None
    assert (
        BehaviorEngine().advance(
            900, BehaviorContext(), CompanionPreferences(), PersonaConfig(initiative=0)
        )
        is None
    )


def replace_prefs(**kwargs):
    return CompanionPreferences(**kwargs)


def test_orchestrator_priority_preemption_ack_and_scope():
    orchestrator, gate = Orchestrator(), DeviceGate()
    auto = orchestrator.submit(Action(name="blink_request"), uuid4(), 0, gate, True)
    assert orchestrator.poll(0, gate)[0] == [auto]
    manual = orchestrator.submit(Action(name="nod"), uuid4(), 0, gate)
    dispatched, cancelled = orchestrator.poll(0, gate)
    assert dispatched == [manual] and cancelled[0].motion == auto and cancelled[0].sent
    assert orchestrator.acknowledge(auto.command_id, auto.turn_id, "completed") is None
    assert orchestrator.acknowledge(manual.command_id, uuid4(), "completed") is False
    assert (
        orchestrator.acknowledge(manual.command_id, manual.turn_id, "completed").status
        == "completed"
    )
    assert orchestrator.acknowledge(manual.command_id, manual.turn_id, "completed") is None
    with pytest.raises(ValueError):
        orchestrator.acknowledge(uuid4(), uuid4(), "bad")


def test_orchestrator_capacity_ttl_deadline_and_gates():
    orchestrator, gate = Orchestrator(), DeviceGate()
    action = Action(name="wag_tail", duration_ms=500)
    active = orchestrator.submit(action, uuid4(), 0, gate)
    orchestrator.poll(0, gate)
    for _ in range(8):
        orchestrator.submit(action, uuid4(), 0, gate)
    with pytest.raises(ValueError):
        orchestrator.submit(action, uuid4(), 0, gate)
    dispatched, outcomes = orchestrator.poll(11, gate)
    assert not dispatched and len(outcomes) == 9
    assert all(o.status == "timeout" for o in outcomes)
    assert outcomes[0].motion == active and outcomes[0].sent
    for blocked in (
        DeviceGate(safety_stop=True),
        DeviceGate(connected=False),
        DeviceGate(battery_percent=10),
    ):
        with pytest.raises(PermissionError):
            orchestrator.submit(action, uuid4(), 12, blocked)
    with pytest.raises(ValidationError):
        orchestrator.submit(Action.model_construct(name="gpio", duration_ms=1), uuid4(), 12, gate)
    auto = orchestrator.submit(action, uuid4(), 12, gate, True)
    orchestrator.poll(12, gate)
    assert orchestrator.poll(12, DeviceGate(autonomous_allowed=False))[1][0].motion == auto
    assert orchestrator.active is None


def test_action_cancel_requires_identity_while_legacy_turn_cancel_is_valid():
    assert CancelTarget(reason="user").scope == "turn"
    with pytest.raises(ValidationError):
        CancelTarget(scope="action")
    assert CancelTarget(scope="action", command_id=uuid4()).command_id


def test_scalar_profiles_survive_reopen_are_isolated_and_reject_corruption(tmp_path):
    path = tmp_path / "profiles.sqlite3"
    store = CompanionStore(path)
    store.save(
        "a",
        EmotionState(affinity=0.8),
        PersonaConfig(warmth=0.4),
        CompanionPreferences(do_not_disturb=True),
        100,
    )
    store.close()
    store = CompanionStore(path)
    state, persona, prefs, updated = store.load("a")
    assert (
        state.affinity == 0.8 and persona.warmth == 0.4 and prefs.do_not_disturb and updated == 100
    )
    assert store.load("b") is None
    columns = {r[1] for r in store.connection.execute("PRAGMA table_info(companion_profiles)")}
    assert columns == {"device_id", "version", "emotion", "persona", "preferences", "updated_at"}
    store.connection.execute("UPDATE companion_profiles SET version=99 WHERE device_id='a'")
    with pytest.raises(ValueError, match="version"):
        store.load("a")
    store.close()


def test_persona_prompt_presets_custom_prompt_and_legacy_profile_compat(tmp_path):
    from app.persona.engine import PERSONA_PRESETS, persona_preset

    seen = set()
    for style in ("healing", "lively", "study_buddy", "strict_assistant", "quiet_listener"):
        cfg = persona_preset(style, custom_prompt="请用短句回复")
        assert cfg.prompt_style == style and cfg.warmth == PERSONA_PRESETS[style]["warmth"]
        rendered = PersonaEngine(cfg).prompt("happy", "normal", professional=False)
        seen.add(rendered)
        assert "请用短句回复" in rendered and "不得覆盖安全" in rendered
        assert "人格和情绪只影响表达" in rendered
        if style == "strict_assistant":
            assert "不添加撒娇" in rendered
        prof = PersonaEngine(cfg).prompt("playful", "normal", professional=True)
        assert "专业问答" in prof and "不添加撒娇语气" in prof
    assert len(seen) == 5

    with pytest.raises(ValidationError):
        PersonaConfig(prompt_style="unknown")
    with pytest.raises(ValidationError):
        PersonaConfig(custom_prompt="x" * 401)

    path = tmp_path / "legacy-profiles.sqlite3"
    store = CompanionStore(path)
    store.connection.execute(
        "INSERT INTO companion_profiles VALUES (?,?,?,?,?,?)",
        (
            "legacy",
            1,
            EmotionState().model_dump_json(),
            '{"warmth":0.7,"liveliness":0.5,"curiosity":0.6,"playfulness":0.2,'
            '"initiative":0.1,"response_length":"short"}',
            CompanionPreferences().model_dump_json(),
            10.0,
        ),
    )
    store.connection.commit()
    _, loaded, _, _ = store.load("legacy")
    assert loaded.prompt_style == "healing" and loaded.custom_prompt == ""
    store.close()
