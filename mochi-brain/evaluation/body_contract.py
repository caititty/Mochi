"""Check portable draft vectors against JSON Schema, runtime models and PCM framing."""

import argparse
import hashlib
import json
import tomllib
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from pydantic import ValidationError

from app.gateway.body_models import BodyHello, BodyStatus
from app.gateway.messages import downlink_adapter, uplink_adapter
from app.speech.pcm import unpack_pcm

ROOT = Path(__file__).resolve().parents[1]
VECTORS = ROOT / "evaluation/fixtures/body-contract-vectors.json"
MANIFEST = ROOT / "protocol/body-contract-manifest.json"
CONTRACT_FILES = (
    "pyproject.toml",
    "uv.lock",
    "protocol/body-readiness.json",
    "protocol/body-hello.schema.json",
    "protocol/body-status.schema.json",
    "protocol/uplink.schema.json",
    "protocol/downlink.schema.json",
    "app/gateway/body_models.py",
    "app/gateway/messages.py",
    "app/gateway/adapters.py",
    "app/gateway/body_runtime.py",
    "app/gateway/device_policy.py",
    "app/gateway/device_auth.py",
    "app/gateway/websocket.py",
    "app/gateway/session.py",
    "app/speech/pcm.py",
    "app/speech/output.py",
    "app/speech/capture.py",
    "app/gateway/frames.py",
    "app/config.py",
    "app/main.py",
    "app/transport.py",
    "config/body-local.example.yaml",
    "config/body-linked-llm.example.yaml",
    "evaluation/fixtures/body-contract-vectors.json",
    "evaluation/body_contract.py",
    "tests/test_body_contract.py",
)
MODELS = {
    "body-hello": BodyHello,
    "body-status": BodyStatus,
    "uplink": uplink_adapter,
    "downlink": downlink_adapter,
}


def load_vectors():
    data = json.loads(VECTORS.read_text())
    identifiers = [
        case["id"] for group in ("cases", "pcm_cases", "session_cases") for case in data[group]
    ]
    if (
        data["format_version"] != 1
        or any(not data[group] for group in ("cases", "pcm_cases", "session_cases"))
        or len(identifiers) != len(set(identifiers))
    ):
        raise ValueError("Missing or duplicate contract vectors")
    return data


def manifest():
    files = {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        for name in sorted(CONTRACT_FILES)
    }
    revision = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    return {
        "format_version": 1,
        "brain_version": tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"],
        "contract_revision": "sha256:" + revision,
        "envelope": "0.1-draft",
        "native_profile": "mochi-body-v1-draft",
        "body_reference": "body-mgmt/0.2-draft",
        "protocol_frozen": False,
        "joint_confirmation": False,
        "hardware_tested": False,
        "files": files,
    }


def check_vectors():
    data = load_vectors()
    results = []
    validators = {
        name: Draft202012Validator(
            json.loads((ROOT / f"protocol/{name}.schema.json").read_text()),
            format_checker=FormatChecker(),
        )
        for name in MODELS
    }
    for case in data["cases"]:
        schema_valid = validators[case["schema"]].is_valid(case["value"])
        try:
            model = MODELS[case["schema"]]
            parse = getattr(model, "model_validate_json", None) or model.validate_json
            parse(json.dumps(case["value"], allow_nan=False))
            runtime_valid = True
        except (ValidationError, ValueError):
            runtime_valid = False
        results.append(
            {
                "id": case["id"],
                "expected": case["valid"],
                "schema_valid": schema_valid,
                "runtime_valid": runtime_valid,
                "passed": schema_valid == runtime_valid == case["valid"],
            }
        )
    for case in data["pcm_cases"]:
        try:
            frame = unpack_pcm(bytes.fromhex(case["hex"]))
            valid = True
            expected = case.get("expected")
            content_matches = expected is None or expected == {
                "turn_id": str(frame.turn_id),
                "sequence": frame.sequence,
                "timestamp_ms": frame.timestamp_ms,
                "payload_bytes": len(frame.data),
            }
        except ValueError:
            valid = False
            content_matches = True
        results.append(
            {
                "id": case["id"],
                "expected": case["valid"],
                "runtime_valid": valid,
                "passed": valid == case["valid"] and content_matches,
            }
        )
    return {
        "passed": all(case["passed"] for case in results),
        "json_cases": len(data["cases"]),
        "pcm_cases": len(data["pcm_cases"]),
        "cases": results,
        "stateful_scenarios_executed_here": False,
        "stateful_scenarios_in_pytest": [case["id"] for case in data["session_cases"]],
        "scope": "Specified stateless vectors only; no claim of total validator equivalence",
        "hardware_tested": False,
        "protocol_frozen": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--write-manifest", action="store_true", help="Explicitly regenerate the draft snapshot"
    )
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    result = check_vectors()
    current = manifest()
    if args.write_manifest and result["passed"]:
        MANIFEST.write_text(json.dumps(current, ensure_ascii=False, indent=2) + "\n")
    result["manifest_current"] = MANIFEST.is_file() and json.loads(MANIFEST.read_text()) == current
    result["contract_revision"] = current["contract_revision"]
    result["passed"] &= result["manifest_current"]
    (args.output_dir / "body-contract.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )
    print(
        json.dumps(
            {
                k: result[k]
                for k in (
                    "passed",
                    "json_cases",
                    "pcm_cases",
                    "manifest_current",
                    "contract_revision",
                )
            }
        )
    )
    raise SystemExit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
