"""One-command launcher for the LAN-reachable Mochi Brain /ws/body WSS service.

Loads isolated MOCHI_BODY_KEYS from .env.body.local (0600) and optionally loads
LLM credentials from .env.llm.local (0600), keeping data in data/body-lan so it
can run alongside the 127.0.0.1:8000 web simulator without conflict.
"""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.local_env import load_private_env  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=["llm", "mock"],
        default="llm" if (ROOT / ".env.llm.local").is_file() else "mock",
        help="Provider mode: live text LLM or offline mock",
    )
    parser.add_argument("--host", help="Override bind IP (defaults to connection-info.json lan_ip)")
    parser.add_argument("--port", type=int, help="Override bind port (defaults to 8443)")
    args = parser.parse_args()

    info_path = ROOT / "certs/body-lan/connection-info.json"
    body_env = ROOT / ".env.body.local"
    if not info_path.is_file() or not body_env.is_file():
        print(
            "Missing Body LAN provisioning; run: .venv/bin/python scripts/setup_body_lan.py",
            file=sys.stderr,
        )
        raise SystemExit(1)

    info = json.loads(info_path.read_text(encoding="utf-8"))
    env = dict(os.environ)
    load_private_env(body_env, env)
    env.setdefault("MOCHI_DATA_DIR", str((ROOT / "data/body-lan").resolve()))

    if args.mode == "llm":
        llm_env = ROOT / ".env.llm.local"
        if not llm_env.is_file():
            print("Missing .env.llm.local; pass --mode mock or configure LLM", file=sys.stderr)
            raise SystemExit(1)
        load_private_env(llm_env, env)
        config = ROOT / "config/body-linked-llm.example.yaml"
    else:
        config = ROOT / "config/body-local.example.yaml"

    host = args.host or info["lan_ip"]
    port = args.port or int(info["port"])
    cert = ROOT / "certs/body-lan/server.pem"
    key = ROOT / "certs/body-lan/server.key"
    mochi_bin = ROOT / ".venv/bin/mochi"

    os.chdir(ROOT)
    os.execve(
        str(mochi_bin),
        [
            str(mochi_bin),
            "serve",
            "--config",
            str(config),
            "--host",
            str(host),
            "--port",
            str(port),
            "--tls-cert",
            str(cert),
            "--tls-key",
            str(key),
        ],
        env,
    )


if __name__ == "__main__":
    main()
