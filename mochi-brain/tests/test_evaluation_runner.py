import asyncio
import copy
import json
import os
import sys

import pytest

from app.evaluation.local import evaluate
from app.evaluation.runner import (
    command,
    junit_result,
    local_result_valid,
    run_evaluation,
    tap_result,
)


@pytest.mark.parametrize(
    "tests,failures,errors,skipped,passed",
    [
        (0, 0, 0, 0, False),
        (2, 0, 0, 0, True),
        (2, 1, 0, 0, False),
        (1, 0, 1, 0, False),
        (1, 0, 0, 1, False),
    ],
)
def test_junit_never_treats_empty_failed_or_skipped_as_passing(
    tmp_path, tests, failures, errors, skipped, passed
):
    path = tmp_path / "junit.xml"
    path.write_text(
        f'<testsuites><testsuite tests="{tests}" failures="{failures}" '
        f'errors="{errors}" skipped="{skipped}" /></testsuites>'
    )
    assert junit_result(path)["passed"] == passed


def test_tap_requires_actual_successful_tests():
    assert tap_result("# pass 2\n# fail 0\n# skipped 0\n")["passed"]
    assert not tap_result("command finished with exit 0")["passed"]
    assert not tap_result("# pass 0\n# fail 0\n# skipped 0\n")["passed"]


@pytest.fixture(scope="module")
def local_report():
    return asyncio.run(evaluate())


def test_local_report_requires_frozen_inputs_all_gates_and_invariants(local_report):
    assert local_result_valid(local_report)
    assert not local_result_valid({"passed": True, "gates": {}})
    for mutation in ("hash", "cases", "metric", "invariant"):
        modified = copy.deepcopy(local_report)
        if mutation == "hash":
            modified["fixture_sha256"] = "different"
        elif mutation == "cases":
            modified["cases"] = []
        elif mutation == "metric":
            modified["metrics"]["routing_accuracy"] = float("nan")
        else:
            modified["cases"][-1]["passed"] = False
        assert not local_result_valid(modified)


def test_source_change_marks_run_failed_and_keeps_artifacts(tmp_path, monkeypatch, local_report):
    from app.evaluation import runner

    counter = iter(["before", "after"])
    monkeypatch.setattr(runner, "fingerprint", lambda: {"sha256": next(counter), "files": {}})

    def fake(arguments, path, seconds=120):
        path.write_text("Synthetic runner unit-test fixture.\n")
        (path.parent / "local.json").write_text(json.dumps(local_report))
        return {"passed": True, "exit_code": 0, "log": path.name}

    monkeypatch.setattr(runner, "command", fake)
    result, directory = run_evaluation(tmp_path, "local")
    assert not result["passed"] and not result["checks"]["inputs_unchanged"]["passed"]
    assert (directory / "report.json").is_file() and "未通过" in (
        directory / "report.md"
    ).read_text()


def test_commands_force_mock_and_timeout_terminates_owned_process(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCHI_PROVIDER_MODE", "http")
    mode_log = tmp_path / "mode.log"
    result = command(
        [sys.executable, "-c", 'import os; print(os.environ["MOCHI_PROVIDER_MODE"])'], mode_log
    )
    assert result["passed"] and mode_log.read_text().strip() == "mock"
    log = tmp_path / "timeout.log"
    result = command(
        [sys.executable, "-c", "import os,time; print(os.getpid(),flush=True); time.sleep(20)"],
        log,
        seconds=0.5,
    )
    assert not result["passed"] and result["deadline_exceeded"]
    pid = int(log.read_text().splitlines()[0])
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
