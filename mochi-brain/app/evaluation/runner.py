"""One command, immutable run directories and explicit checks with nonzero failure exit."""

import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]


def fingerprint(root=ROOT):
    paths = set()
    for pattern in (
        "app/**/*.py",
        "tests/**/*.py",
        "evaluation/*.py",
        "scripts/*.py",
        "evaluation/fixtures/*.json",
        "protocol/**/*.json",
        "config/*.yaml",
        "simulator/src/*",
        "simulator/tests/*",
    ):
        paths.update(path for path in root.glob(pattern) if path.is_file())
    paths.update(
        root / name
        for name in (
            "pyproject.toml",
            "uv.lock",
            "simulator/package.json",
            "simulator/package-lock.json",
            "config/default.yaml",
            "scripts/simulator.sh",
        )
    )
    files = {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(paths)
        if path.is_file()
    }
    digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    return {"sha256": digest, "files": files}


def junit_result(path: Path):
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else root.findall(".//testsuite")
    totals = {
        key: sum(int(suite.get(key, 0)) for suite in suites)
        for key in ("tests", "failures", "errors", "skipped")
    }
    totals["passed"] = totals["tests"] > 0 and not any(
        totals[key] for key in ("failures", "errors", "skipped")
    )
    return totals


def tap_result(text: str):
    def count(name):
        matches = re.findall(rf"^# {name} (\d+)\s*$", text, re.M)
        return int(matches[-1]) if matches else None

    passed, failed, skipped = count("pass"), count("fail"), count("skipped")
    return {
        "tests_passed": passed,
        "failures": failed,
        "skipped": skipped,
        "passed": passed is not None and passed > 0 and failed == 0 and skipped == 0,
    }


def stop_process_group(process):
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


def command(arguments, log_path: Path, seconds=120):
    start = time.perf_counter()
    status = None
    timed_out = False
    try:
        with log_path.open("w") as output:
            process = subprocess.Popen(
                arguments,
                cwd=ROOT,
                env={
                    **os.environ,
                    "MOCHI_PROVIDER_MODE": "mock",
                    "MOCHI_BODY_ENABLED": "false",
                    "MOCHI_OWNER_ENABLED": "false",
                },
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            try:
                status = process.wait(timeout=seconds)
            except subprocess.TimeoutExpired:
                timed_out = True
                stop_process_group(process)
                output.write("\nEvaluation command deadline exceeded.\n")
            except BaseException:
                stop_process_group(process)
                raise
    except OSError:
        log_path.write_text("Required evaluation executable is unavailable.\n")
    return {
        "passed": status == 0,
        "exit_code": status,
        "deadline_exceeded": timed_out,
        "elapsed_s": round(time.perf_counter() - start, 3),
        "log": log_path.name,
    }


def write_json(path: Path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def local_result_valid(data):
    import math

    from app.evaluation.local import load_fixture

    fixture, digest = load_fixture()
    try:
        expected = fixture["thresholds"]
        ids = {item["id"] for key in ("routing", "rag") for item in fixture[key]} | {
            "memory-trace",
            "state-walk",
        }
        return (
            data["fixture_sha256"] == digest
            and data["thresholds"] == expected
            and set(data["metrics"]) == set(data["gates"]) == set(expected)
            and {case["id"] for case in data["cases"]} == ids
            and all(
                math.isfinite(data["metrics"][name])
                and 0 <= data["metrics"][name] <= 1
                and data["metrics"][name] >= threshold
                and data["gates"][name] is True
                for name, threshold in expected.items()
            )
            and all(
                case["passed"] is True for case in data["cases"] if case["category"] == "invariants"
            )
            and data["passed"] is True
        )
    except (KeyError, TypeError, ValueError):
        return False


def markdown(report):
    lines = [
        f"# Mochi 系统评测 · {report['run_id']}",
        f"\n日期：{report['created_at']}；范围：{report['suite']}。模式固定为 Mock。",
        f"\n总结果：**{'通过' if report['passed'] else '未通过'}**。",
        "\n| 检查 | 结果 |",
        "|---|---|",
    ]
    for name, item in report["checks"].items():
        lines.append(f"| {name} | {'通过' if item['passed'] else '未通过'} |")
    local = report.get("local", {})
    if local and "metrics" in local and "thresholds" in local:
        lines.extend(["\n| 固定合成测试集指标 | 实测 | 门槛 |", "|---|---:|---:|"])
        for name, value in local["metrics"].items():
            lines.append(f"| {name} | {value:.3f} | {local['thresholds'][name]:.3f} |")
    if "python_tests" in report:
        units = report["python_tests"]
        lines.append(
            f"\nPython：{units['tests']} 项，失败 {units['failures']}，"
            f"错误 {units['errors']}，跳过 {units['skipped']}。"
        )
        lines.append(f"第三方警告：{report.get('warning_count', 0)}，详见 pytest.log。")
    lines.extend(
        [
            "\n向量为本机哈希夹具，回答为原文摘录；上述指标不代表真实语义模型质量。",
            "\n真实模型质量、真人收音/声学、浏览器文件选择器和实体 Body 均未运行。",
            f"\n代码指纹：`{report['source']['sha256']}`。",
            "\n当前目录中的 JSON、JUnit、日志是该次运行的原始证据；失败不会改写历史运行。",
        ]
    )
    return "\n".join(lines) + "\n"


def run_evaluation(output_root: Path | None = None, suite="full"):
    if suite not in {"local", "full"}:
        raise ValueError("Unknown evaluation suite")
    stamp = datetime.now(ZoneInfo("Asia/Shanghai"))
    identity = f"{stamp:%Y%m%d-%H%M%S}-{uuid4().hex[:8]}"
    directory = (output_root or ROOT / "evaluation/runs").resolve() / identity
    directory.mkdir(parents=True, exist_ok=False)
    report = {
        "schema_version": 1,
        "run_id": identity,
        "created_at": stamp.isoformat(),
        "suite": suite,
        "mode": "mock",
        "source": fingerprint(),
        "checks": {},
        "passed": False,
        "not_run": {
            "real_model_quality": "No real credentials or model requests used",
            "acoustics": "No microphone/speaker quality measurement",
            "browser_file_picker": "CLI evaluator does not automate the browser",
            "real_body": "No physical hardware connected",
        },
    }
    checks = report["checks"]
    try:
        checks["fixed_local_suite"] = command(
            [
                sys.executable,
                "-m",
                "app.evaluation.local",
                "--output",
                str(directory / "local.json"),
            ],
            directory / "local.log",
        )
        if (directory / "local.json").is_file():
            local = json.loads((directory / "local.json").read_text())
            report["local"] = local
            checks["fixed_local_suite"]["passed"] &= local_result_valid(local)
        else:
            checks["fixed_local_suite"]["passed"] = False
        if suite == "full":
            checks["python_tests"] = command(
                [sys.executable, "-m", "pytest", "-q", f"--junitxml={directory / 'junit.xml'}"],
                directory / "pytest.log",
            )
            if (directory / "junit.xml").is_file():
                units = junit_result(directory / "junit.xml")
                report["python_tests"] = units
                checks["python_tests"]["passed"] &= units["passed"]
            else:
                checks["python_tests"]["passed"] = False
            warnings = re.findall(r"(\d+) warnings?\b", (directory / "pytest.log").read_text())
            report["warning_count"] = int(warnings[-1]) if warnings else 0
            for label, arguments in (
                (
                    "python_lint",
                    [
                        sys.executable,
                        "-m",
                        "ruff",
                        "check",
                        "app",
                        "tests",
                        "evaluation",
                        "scripts",
                    ],
                ),
                (
                    "python_format",
                    [
                        sys.executable,
                        "-m",
                        "ruff",
                        "format",
                        "--check",
                        "app",
                        "tests",
                        "evaluation",
                        "scripts",
                    ],
                ),
                ("frontend_build", ["sh", "scripts/simulator.sh", "build"]),
                ("frontend_tests", ["sh", "scripts/simulator.sh", "test"]),
                (
                    "network_restart",
                    [
                        sys.executable,
                        "evaluation/phase6_network.py",
                        "--output-dir",
                        str(directory / "network"),
                    ],
                ),
                (
                    "body_network",
                    [
                        sys.executable,
                        "evaluation/phase7_network.py",
                        "--output-dir",
                        str(directory / "body-network"),
                    ],
                ),
                (
                    "owner_network",
                    [
                        sys.executable,
                        "evaluation/owner_network.py",
                        "--output-dir",
                        str(directory / "owner-network"),
                    ],
                ),
                (
                    "wss_network",
                    [
                        sys.executable,
                        "evaluation/wss_network.py",
                        "--output-dir",
                        str(directory / "wss-network"),
                    ],
                ),
                (
                    "independent_services",
                    [
                        sys.executable,
                        "evaluation/brain_acceptance.py",
                        "--output-dir",
                        str(directory / "independent-services"),
                    ],
                ),
                (
                    "body_contract",
                    [
                        sys.executable,
                        "evaluation/body_contract.py",
                        "--output-dir",
                        str(directory / "body-contract"),
                    ],
                ),
            ):
                checks[label] = command(arguments, directory / f"{label}.log")
            frontend = tap_result((directory / "frontend_tests.log").read_text())
            report["frontend_tests"] = frontend
            checks["frontend_tests"]["passed"] &= frontend["passed"]
            network_path = directory / "network/network.json"
            if network_path.is_file():
                network = json.loads(network_path.read_text())
                report["network"] = network
                checks["network_restart"]["passed"] &= network.get("passed") is True
            else:
                checks["network_restart"]["passed"] = False
            body_path = directory / "body-network/body-network.json"
            if body_path.is_file():
                body = json.loads(body_path.read_text())
                report["body_network"] = body
                checks["body_network"]["passed"] &= body.get("passed") is True
            else:
                checks["body_network"]["passed"] = False
            owner_path = directory / "owner-network/owner-network.json"
            if owner_path.is_file():
                owner = json.loads(owner_path.read_text())
                report["owner_network"] = owner
                checks["owner_network"]["passed"] &= owner.get("passed") is True
            else:
                checks["owner_network"]["passed"] = False
            wss_path = directory / "wss-network/wss-network.json"
            if wss_path.is_file():
                wss = json.loads(wss_path.read_text())
                report["wss_network"] = wss
                checks["wss_network"]["passed"] &= wss.get("passed") is True
            else:
                checks["wss_network"]["passed"] = False
            services_path = directory / "independent-services/brain-acceptance.json"
            if services_path.is_file():
                services = json.loads(services_path.read_text())
                report["independent_services"] = services
                checks["independent_services"]["passed"] &= services.get("passed") is True
            else:
                checks["independent_services"]["passed"] = False
            contract_path = directory / "body-contract/body-contract.json"
            if contract_path.is_file():
                contract = json.loads(contract_path.read_text())
                report["body_contract"] = contract
                checks["body_contract"]["passed"] &= (
                    contract.get("passed") is True and contract.get("manifest_current") is True
                )
            else:
                checks["body_contract"]["passed"] = False
        after = fingerprint()
        checks["inputs_unchanged"] = {"passed": after["sha256"] == report["source"]["sha256"]}
        report["passed"] = all(check["passed"] for check in checks.values())
    except Exception as error:
        report["error_type"] = type(error).__name__
        report["passed"] = False
    finally:
        write_json(directory / "report.json", report)
        (directory / "report.md").write_text(markdown(report))
    return report, directory
