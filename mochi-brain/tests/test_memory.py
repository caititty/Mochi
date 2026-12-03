import math
import time
from uuid import uuid4

import pytest

from app.memory.engine import MemoryEngine
from app.storage.library import LibraryStore


@pytest.fixture
def memory():
    store = LibraryStore()
    yield MemoryEngine(store, "owner")
    store.close()


def test_candidate_dedup_conflict_confirmation_and_cas(memory):
    first = memory.add("semantic", "饮品", "喜欢茶。")
    assert memory.add("semantic", "饮品", "喜欢茶") == first
    assert memory.search("茶") == []
    memory.decide(first, 1, True)
    assert memory.search("茶")[0]["id"] == first
    second = memory.add("semantic", "饮品", "喜欢咖啡")
    assert memory.list()[0]["status"] == "conflict"
    with pytest.raises(ValueError):
        memory.decide(second, 2, True)
    memory.decide(second, 1, True)
    assert memory.search("茶") == []
    assert memory.search("咖啡")[0]["id"] == second
    states = {row["id"]: row["status"] for row in memory.list()}
    assert states[first] == "superseded" and states[second] == "confirmed"


def test_edit_reject_delete_reopen_and_owner_isolation(memory, tmp_path):
    item = memory.add("event", "旅行", "昨天去了海边")
    memory.decide(item, 1, True)
    memory.edit(item, 2, "今天去了森林")
    assert not memory.search("森林")
    memory.decide(item, 3, False)
    assert memory.list()[0]["status"] == "rejected"
    other = MemoryEngine(memory.store, "other")
    with pytest.raises(ValueError):
        other.edit(item, 4, "越权内容")
    assert other.list() == []
    with pytest.raises(ValueError):
        memory.delete(item, 1)
    memory.delete(item, 4)
    assert not memory.list()
    path = tmp_path / "library.sqlite3"
    store = LibraryStore(path)
    engine = MemoryEngine(store, "a")
    identity = engine.add("semantic", "专业", "计算机科学")
    engine.decide(identity, 1, True)
    store.close()
    store = LibraryStore(path)
    assert MemoryEngine(store, "a").search("计算机")[0]["id"] == identity
    store.close()


@pytest.mark.parametrize(
    "user,expected",
    [
        ("我喜欢薄荷绿", 1),
        ("我不喜欢薄荷绿", 1),
        ("我叫小林", 1),
        ("我的专业是计算机", 1),
        ("记住这件事：今天完成论文", 1),
        ("也许我喜欢薄荷绿", 0),
        ("他喜欢薄荷绿", 0),
    ],
)
def test_only_explicit_statements_become_unconfirmed_candidates(memory, user, expected):
    session, turn = str(uuid4()), str(uuid4())
    memory.commit(session, turn, user, "已收到")
    assert len(memory.list()) == expected
    assert all(row["status"] == "candidate" and row["source_turn"] == turn for row in memory.list())
    assert not memory.search("薄荷绿")
    assert memory.history()[0]["turn_count"] == 1
    assert user in memory.history()[0]["summary"]
    memory.commit(session, turn, user, "已收到")
    assert memory.history()[0]["turn_count"] == 1
    memory.delete_history(session)
    assert not memory.search("薄荷绿")
    assert not memory.history() and not memory.list()


def test_favorites_are_not_mutually_exclusive(memory):
    session = str(uuid4())
    memory.commit(session, str(uuid4()), "我喜欢茶", "好")
    first = memory.list()[0]
    memory.decide(first["id"], 1, True)
    memory.commit(session, str(uuid4()), "我喜欢绿茶", "好")
    assert memory.list()[0]["status"] == "candidate"
    memory.commit(session, str(uuid4()), "我不喜欢茶", "好")
    assert memory.list()[0]["status"] == "conflict"


def test_context_budget_time_filter_and_retention_keep_confirmed_facts(memory):
    item = memory.add("semantic", "喜好", "我喜欢蓝色")
    memory.decide(item, 1, True)
    assert not memory.search("蓝色", since=time.time() + 1)
    assert not memory.search("蓝色", until=1)
    assert not memory.search("蓝色", budget=2)
    assert not memory.search("🧸")
    session = str(uuid4())
    memory.commit(session, str(uuid4()), "我喜欢薄荷绿", "好")
    candidate = memory.list()[0]
    memory.decide(candidate["id"], 1, True)
    memory.max_turns = 3
    for i in range(5):
        memory.commit(session, str(uuid4()), f"聊天{i}", "好")
    assert memory.history()[0]["turn_count"] == 3
    assert memory.search("薄荷绿")
    memory.delete_history(session)
    # Retained standalone facts remain; explicit source-linked facts were removed with their source.
    assert memory.search("蓝色")


def test_turn_and_session_identity_are_device_scoped(memory):
    session, turn = str(uuid4()), str(uuid4())
    memory.commit(session, turn, "你好", "你好")
    other = MemoryEngine(memory.store, "other")
    for args in ((session, str(uuid4()), "x", "y"), (str(uuid4()), turn, "x", "y")):
        with pytest.raises(ValueError):
            other.commit(*args)
    with pytest.raises(ValueError):
        other.add("semantic", "key", "value", source_turn=turn)
    with pytest.raises(ValueError):
        other.session_turns(session)


def test_candidate_failure_does_not_partially_commit_turn(memory, monkeypatch):
    def fail(*args, **kwargs):
        raise ValueError("quota")

    monkeypatch.setattr(memory, "add", fail)
    with pytest.raises(ValueError):
        memory.commit(str(uuid4()), str(uuid4()), "我喜欢茶", "好")
    assert not memory.history()
    assert not memory.store.rows("SELECT * FROM turns")


@pytest.mark.parametrize("importance", [-1, 2, math.nan, math.inf])
def test_invalid_importance(memory, importance):
    with pytest.raises(ValueError):
        memory.add("semantic", "key", "value", importance)


def test_schema_contains_no_audio_and_unknown_version_is_preserved(tmp_path):
    path = tmp_path / "library.sqlite3"
    store = LibraryStore(path)
    tables = {
        row["name"] for row in store.rows("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert "turns" in tables and not any("audio" in name for name in tables)
    store.db.execute("UPDATE library_meta SET version=99")
    store.db.commit()
    store.close()
    with pytest.raises(ValueError, match="schema"):
        LibraryStore(path)
