import argparse
import asyncio
import hashlib
import json
import math
import random
import statistics
import time
from pathlib import Path
from uuid import uuid4

from app.agent.harness import route
from app.behavior.engine import BehaviorContext, BehaviorEngine, BehaviorState
from app.config import ProviderSettings
from app.emotion.engine import EmotionEngine
from app.gateway.messages import Action
from app.memory.engine import MemoryEngine
from app.orchestrator.engine import DeviceGate, Orchestrator
from app.persona.engine import CompanionPreferences, PersonaConfig
from app.providers.registry import create_mock_providers
from app.rag.engine import KnowledgeEngine
from app.storage.library import LibraryStore

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "evaluation/fixtures/phase6.json"


def load_fixture(path=FIXTURE):
    raw = path.read_bytes()
    data = json.loads(raw)
    assert data["schema_version"] == 1
    for group in ("routing", "rag"):
        ids = [item["id"] for item in data[group]]
        assert len(ids) == len(set(ids)) and ids
    names = [item["name"] for item in data["documents"]]
    assert len(names) == len(set(names))
    assert all(set(item["relevant"]) <= set(names) for item in data["rag"])
    return data, hashlib.sha256(raw).hexdigest()


def state_walk(seed=6029, steps=5000):
    rng = random.Random(seed)
    emotion, behavior, orchestrator = (
        EmotionEngine(),
        BehaviorEngine(random.Random(seed)),
        Orchestrator(),
    )
    signals = (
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
        "conversation",
    )
    seen, dispatched = set(), set()
    now = 0.0
    for _ in range(steps):
        before = emotion.state
        emotion.apply(rng.choice(signals), rng.random())
        for key in ("valence", "arousal", "affinity", "energy", "curiosity"):
            value = getattr(emotion.state, key)
            assert math.isfinite(value) and (-1 if key == "valence" else 0) <= value <= 1
            assert abs(value - getattr(before, key)) <= 0.120000001
        elapsed = rng.random() * 15
        now += elapsed
        emotion.advance(elapsed)
        context = BehaviorContext(
            connected=rng.random() > 0.1,
            safety_stop=rng.random() < 0.1,
            battery_percent=rng.choice([0, 10, 11, 20, 80]),
            charging=rng.random() < 0.2,
            active=rng.random() < 0.3,
            activity=rng.choice(["LISTENING", "THINKING", "SPEAKING"]),
            touched=rng.random() < 0.2,
            scene=rng.choice(["normal", "quiet", "study", "rest"]),
            hour=rng.randrange(24),
        )
        prefs = CompanionPreferences(do_not_disturb=rng.random() < 0.2)
        decision = behavior.advance(elapsed, context, prefs, PersonaConfig())
        seen.add(behavior.state.value)
        if context.safety_stop:
            assert behavior.state == "SAFETY_STOP" and decision is None
        if prefs.do_not_disturb:
            assert decision is None
        gate = DeviceGate(
            context.connected,
            context.safety_stop,
            context.battery_percent,
            not prefs.do_not_disturb,
        )
        if rng.random() < 0.5:
            try:
                orchestrator.submit(
                    Action(name=rng.choice(["nod", "wag_tail", "blink_request", "rest"])),
                    uuid4(),
                    now,
                    gate,
                    rng.random() < 0.5,
                )
            except (ValueError, PermissionError):
                pass
        commands, _ = orchestrator.poll(now, gate)
        assert len(commands) <= 1 and len(orchestrator.queue) <= 8
        for command in commands:
            assert gate.motion_allowed and command.command_id not in dispatched
            dispatched.add(command.command_id)
        if not gate.motion_allowed:
            assert orchestrator.active is None and not orchestrator.queue
        if orchestrator.active and rng.random() < 0.5:
            active = orchestrator.active
            result = orchestrator.acknowledge(active.command_id, active.turn_id, "completed")
            assert result and orchestrator.active is None
    assert seen == {state.value for state in BehaviorState}
    return {
        "passed": True,
        "seed": seed,
        "steps": steps,
        "states": sorted(seen),
        "unique_commands": len(dispatched),
    }


def memory_trace(store):
    memory = MemoryEngine(store, "memory-eval")
    session = str(uuid4())
    memory.commit(session, str(uuid4()), "我喜欢薄荷绿吗？", "这不是确定陈述。")
    assert not memory.list(), "A question must not be extracted as a statement"
    memory.commit(session, str(uuid4()), "我喜欢薄荷绿", "收到")
    item = memory.list()[0]
    assert item["status"] == "candidate" and not memory.search("薄荷绿")
    memory.decide(item["id"], 1, True)
    assert memory.search("薄荷绿")[0]["id"] == item["id"]
    memory.commit(session, str(uuid4()), "我不喜欢薄荷绿", "收到")
    conflict = memory.list()[0]
    assert conflict["status"] == "conflict"
    memory.decide(conflict["id"], 1, True)
    assert memory.search("薄荷绿")[0]["content"] == "我不喜欢薄荷绿"
    assert not MemoryEngine(store, "other").search("薄荷绿")
    memory.delete_history(session)
    assert not memory.search("薄荷绿") and not memory.history()
    return {
        "passed": True,
        "checks": [
            "questions_not_statements",
            "unconfirmed_excluded",
            "explicit_confirmation",
            "conflict_replacement",
            "device_isolation",
            "delete_cascades",
        ],
    }


async def evaluate():
    fixture, digest = load_fixture()
    cases = []
    for item in fixture["routing"]:
        actual = route(item["text"]).value
        cases.append(
            {
                "id": item["id"],
                "category": "routing",
                "passed": actual == item["intent"],
                "expected": item["intent"],
                "actual": actual,
            }
        )
    store = LibraryStore()
    providers = create_mock_providers(ProviderSettings())
    knowledge = KnowledgeEngine(store, "rag-eval", providers)
    citation_good = citation_total = 0
    durations = []
    try:
        for document in fixture["documents"]:
            await knowledge.ingest(document["name"], document["text"].encode())
        for item in fixture["rag"]:
            start = time.perf_counter()
            answer = await knowledge.answer(item["query"])
            durations.append((time.perf_counter() - start) * 1000)
            names = list(dict.fromkeys(hit["name"] for hit in answer["sources"]))[:3]
            relevant = item["relevant"]
            reciprocal = next(
                (1 / (index + 1) for index, name in enumerate(names) if name in relevant), 0
            )
            for hit in answer["sources"]:
                citation_total += 1
                original = knowledge.read(hit["id"])
                citation_good += int(
                    original["text"] == hit["text"] and original["version"] == hit["version"]
                )
            cases.append(
                {
                    "id": item["id"],
                    "category": "rag",
                    "passed": bool(reciprocal) if relevant else not names,
                    "expected": relevant,
                    "actual": names,
                    "reciprocal_rank": reciprocal,
                }
            )
        other = KnowledgeEngine(store, "other-device", providers)
        assert not (await other.answer("薄荷绿"))["sources"]
        for name, operation in (
            ("memory-trace", lambda: memory_trace(store)),
            ("state-walk", state_walk),
        ):
            try:
                details = operation()
                cases.append(
                    {"id": name, "category": "invariants", "passed": True, "details": details}
                )
            except AssertionError as error:
                cases.append(
                    {
                        "id": name,
                        "category": "invariants",
                        "passed": False,
                        "error": str(error)[:200],
                    }
                )
    finally:
        store.close()
    routed = [case for case in cases if case["category"] == "routing"]
    positive = [case for case in cases if case["category"] == "rag" and case["expected"]]
    negative = [case for case in cases if case["category"] == "rag" and not case["expected"]]
    metrics = {
        "routing_accuracy": sum(case["passed"] for case in routed) / len(routed),
        "rag_hit_at_3": sum(case["passed"] for case in positive) / len(positive),
        "rag_mrr_at_3": sum(case["reciprocal_rank"] for case in positive) / len(positive),
        "negative_abstention": sum(case["passed"] for case in negative) / len(negative),
        "citation_validity": citation_good / citation_total if citation_total else 0,
    }
    gates = {name: metrics[name] >= threshold for name, threshold in fixture["thresholds"].items()}
    timings = sorted(durations)
    return {
        "schema_version": 1,
        "fixture_sha256": digest,
        "mode": "mock-local-hash-extractive",
        "metrics": metrics,
        "thresholds": fixture["thresholds"],
        "gates": gates,
        "cases": cases,
        "passed": all(gates.values())
        and all(case["passed"] for case in cases if case["category"] == "invariants"),
        "software_retrieval_ms": {
            "count": len(timings),
            "p50": statistics.median(timings),
            "p95": timings[math.ceil(len(timings) * 0.95) - 1],
        },
        "external_calls": 0,
        "limits": [
            "Synthetic fixed set; not a semantic-model benchmark",
            "No paid API, human microphone, acoustic or real Body evaluation",
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = asyncio.run(evaluate())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(
        json.dumps(
            {
                "passed": report["passed"],
                "metrics": report["metrics"],
                "failed_cases": [case["id"] for case in report["cases"] if not case["passed"]],
            },
            ensure_ascii=False,
        )
    )
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
