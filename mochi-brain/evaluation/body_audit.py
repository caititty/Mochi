"""Read-only comparison with the sibling Body project; never imports its environment."""

import argparse
import hashlib
import json
from pathlib import Path

import jsonschema

from app.gateway.body_models import BodyStatus

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "status.schema.json",
    "status.example.json",
    "command.schema.json",
    "command.example.json",
    "gatt.json",
)


def audit(body_root):
    reference = ROOT / "protocol/body-reference"
    current = body_root / "protocol/body"
    files = {}
    for name in FILES:
        snapshot = (reference / name).read_bytes()
        live = (current / name).read_bytes()
        files[name] = {
            "snapshot_sha256": hashlib.sha256(snapshot).hexdigest(),
            "body_sha256": hashlib.sha256(live).hexdigest(),
            "matches": snapshot == live,
        }
    for name in ("status", "command"):
        jsonschema.validate(
            json.loads((current / f"{name}.example.json").read_text()),
            json.loads((current / f"{name}.schema.json").read_text()),
            format_checker=jsonschema.FormatChecker(),
        )
    BodyStatus.model_validate_json((current / "status.example.json").read_text())
    return {
        "passed": all(item["matches"] for item in files.values()),
        "body_root": str(body_root.resolve()),
        "files": files,
        "examples_valid": True,
        "protocol_frozen": False,
        "joint_confirmation": False,
        "hardware_tested": False,
        "remaining": [
            "Body must implement mochi-body-v1-draft transport and cancellation ACKs",
            "Mapping to local authenticated seq/epoch/deadline admission is unconfirmed",
            "Local motor limits remain unreviewed; no Brain physical actuation approval",
            "WSS deployment, Opus interoperability and physical tests remain open",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--body-root", type=Path, default=ROOT.parent / "mochi-body")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.body_root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(
        json.dumps(
            {"passed": result["passed"], "hardware_tested": False, "report": str(args.output)}
        )
    )
    raise SystemExit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
