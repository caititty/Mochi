import asyncio
from uuid import uuid4

import pytest
from test_speech_websocket import audio_connected
from test_websocket import connected

from app.config import ProviderSettings, Settings
from app.evaluation.local import evaluate, load_fixture, state_walk
from app.main import create_app
from app.providers.base import TextChunk
from app.providers.policy import ProviderUnavailable

FIXTURE, _ = load_fixture()


@pytest.mark.parametrize("case", FIXTURE["routing"], ids=lambda case: case["id"])
def test_fixed_intent_cases(case):
    from app.agent.harness import route

    assert route(case["text"]).value == case["intent"]


@pytest.mark.parametrize("seed", [6029, 6030, 6031])
def test_seeded_state_and_emotion_walk(seed):
    report = state_walk(seed, 1500)
    assert report["passed"] and len(report["states"]) == 10


async def test_frozen_local_evaluation_gates():
    result = await evaluate()
    assert result["passed"], [case for case in result["cases"] if not case["passed"]]
    assert result["external_calls"] == 0


@pytest.fixture
async def app(tmp_path):
    instance = create_app(
        Settings(data_dir=tmp_path, provider=ProviderSettings(mock_delay_s=0.002))
    )
    async with instance.router.lifespan_context(instance):
        yield instance


async def test_many_completed_turns_keep_context_and_saved_history_bounded(app):
    async with connected(app) as socket:
        session = next(iter(app.state.hub.sessions.values()))
        for index in range(20):
            await socket.send(
                socket.event("text_input", {"text": f"第 {index} 次聊天"}, str(uuid4()))
            )
            await socket.until("behavior_plan")
            await socket.until("device_snapshot", lambda m: m["payload"]["active_turn"] is None)
        assert len(session.agent.history) == 12
        assert session.library.memory.history()[0]["turn_count"] == 20
        assert len(session.agent.context("继续")) <= 14
        assert app.state.bus.failed_handlers == 0


async def test_provider_partial_failure_does_not_commit_and_next_turn_recovers(app):
    closed = []

    class PartialFailure:
        async def stream(self, request):
            try:
                yield TextChunk(text="未完成片段", simulated=True)
                raise ProviderUnavailable("private-vendor-response")
            finally:
                closed.append(True)

    async with connected(app) as socket:
        session = next(iter(app.state.hub.sessions.values()))
        original = session.providers.llm
        session.providers.llm = PartialFailure()
        await socket.send(socket.event("text_input", {"text": "失败测试"}, str(uuid4())))
        await socket.until("text_delta")
        error = await socket.until("error")
        assert "private-vendor-response" not in str(error)
        await socket.until("device_snapshot", lambda m: m["payload"]["active_turn"] is None)
        assert (
            closed == [True] and not session.agent.history and not session.library.memory.history()
        )
        assert session.providers.policy.records[-1].attempts == 1
        session.providers.llm = original
        await socket.send(socket.event("text_input", {"text": "恢复测试"}, str(uuid4())))
        await socket.until("behavior_plan")
        await socket.until("device_snapshot", lambda m: m["payload"]["active_turn"] is None)
        assert session.library.memory.history()[0]["turn_count"] == 1


async def test_turn_deadline_cancels_hanging_provider_and_keeps_connection(app):
    closed = []

    class Hanging:
        async def stream(self, request):
            try:
                await asyncio.Event().wait()
                yield
            finally:
                closed.append(True)

    async with connected(app) as socket:
        session = next(iter(app.state.hub.sessions.values()))
        app.state.hub.settings.turn_timeout_s = 0.03
        session.providers.llm = Hanging()
        await socket.send(socket.event("text_input", {"text": "超时测试"}, str(uuid4())))
        await socket.until("error")
        await socket.until("device_snapshot", lambda m: m["payload"]["active_turn"] is None)
        assert closed and not session.library.memory.history()
        await socket.send(socket.event("ping", {}))
        await socket.until("pong")


async def test_repeated_voice_interrupts_never_commit_partial_text_or_audio(app):
    async with audio_connected(app, auto_ack=False) as socket:
        session = next(iter(app.state.hub.sessions.values()))
        for index in range(5):
            turn = str(uuid4())
            await socket.send(
                socket.event("text_input", {"text": f"语音打断{index}", "speak": True}, turn)
            )
            await socket.until("pcm")
            await socket.send(socket.event("interrupt", {"reason": "user"}, turn))
            await socket.until("cancel", lambda m, current=turn: m["turn_id"] == current)
            await socket.until("device_snapshot", lambda m: m["payload"]["active_turn"] is None)
            assert session.audio_output is None and not session.agent.history
        assert not session.library.memory.history()
        await socket.send(socket.event("text_input", {"text": "现在几点"}, str(uuid4())))
        reply = await socket.until("behavior_plan")
        assert "北京时间" in reply["payload"]["text"]


async def test_safety_cancels_reply_without_cancelling_private_import_task(app):
    # Safety blocks Body output; private data operations remain available without motor access.
    async with connected(app) as socket:
        await socket.send(socket.event("temperature_status", {"celsius": 50}))
        await socket.until("device_snapshot", lambda m: m["payload"]["safety_stop"])
        event = socket.event(
            "library_request", {"op": "memory_add", "key": "测试", "content": "候选数据"}
        )
        await socket.send(event)
        await socket.until("library_result")
        await socket.send(socket.event("action_request", {"name": "nod"}, str(uuid4())))
        assert (await socket.until("error"))["payload"]["code"] == "device_unavailable"


async def test_punctuation_document_cannot_poison_or_replace_valid_index():
    from app.providers.registry import create_mock_providers
    from app.rag.engine import KnowledgeEngine
    from app.storage.library import LibraryStore

    store = LibraryStore()
    engine = KnowledgeEngine(store, "noise", create_mock_providers(ProviderSettings()))
    created = await engine.ingest("valid.txt", b"Mochi storage uses SQLite")
    for name, version in [("noise.txt", None), ("valid.txt", 1)]:
        with pytest.raises(ValueError):
            await engine.ingest(name, b"!!!", expected_version=version)
    assert (await engine.answer("SQLite"))["sources"][0]["document_id"] == created["id"]
    assert len(engine.list()) == 1 and engine.list()[0]["version"] == 1
    store.close()


def test_empty_vector_memories_are_rejected_without_breaking_existing_records():
    import json

    from app.memory.engine import MemoryEngine
    from app.storage.library import LibraryStore

    store = LibraryStore()
    memory = MemoryEngine(store, "noise")
    valid = memory.add("semantic", "偏好", "喜欢薄荷绿")
    memory.decide(valid, 1, True)
    with pytest.raises(ValueError):
        memory.add("semantic", "empty", "!!!")
    with pytest.raises(ValueError):
        memory.edit(valid, 2, "!!!")
    assert memory.search("薄荷绿")[0]["id"] == valid
    legacy = memory.add("semantic", "legacy", "old placeholder")
    store.db.execute("UPDATE memories SET vector=? WHERE id=?", (json.dumps([0] * 64), legacy))
    store.db.commit()
    with pytest.raises(ValueError):
        memory.decide(legacy, 1, True)
    assert memory.search("薄荷绿")[0]["id"] == valid
    store.close()


@pytest.mark.parametrize("text", ["我不喜欢被打扰", "今天不开心", "有些难过", "感觉压力很大"])
def test_explicit_negative_language_uses_gentle_expression(text):
    from app.emotion.engine import EmotionEngine

    emotion = EmotionEngine()
    before = emotion.state.valence
    emotion.text(text)
    assert emotion.mood() == "gentle" and emotion.state.valence <= before
