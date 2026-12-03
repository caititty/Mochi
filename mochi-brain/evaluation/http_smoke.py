"""Start the real local CLI server, verify HTTP, then stop only that child process."""

import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx


def main():
    root = Path(__file__).resolve().parents[1]
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    started = time.perf_counter()
    with (root / "evaluation/http-server.log").open("w") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "app.cli", "serve", "--port", str(port)],
            cwd=root,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            with httpx.Client(timeout=0.5, trust_env=False) as client:
                for _ in range(100):
                    if process.poll() is not None:
                        raise RuntimeError("Server exited; inspect evaluation/http-server.log")
                    try:
                        response = client.get(f"http://127.0.0.1:{port}/health")
                        response.raise_for_status()
                        break
                    except httpx.TransportError:
                        time.sleep(0.05)
                else:
                    raise RuntimeError("Server startup timed out")
                health = response.json()
                assert health["status"] == "ok" and health["simulated"] is True
                api = client.get(f"http://127.0.0.1:{port}/openapi.json")
                api.raise_for_status()
                assert "/health" in api.json()["paths"]
                report = {
                    "http_status": response.status_code,
                    "openapi_status": api.status_code,
                    "health": health,
                    "startup_and_checks_ms": round((time.perf_counter() - started) * 1000, 2),
                    "note": "Real local HTTP; model capabilities are mock only",
                }
                (root / "evaluation/http-smoke.json").write_text(
                    json.dumps(report, ensure_ascii=False, indent=2) + "\n"
                )
                print(json.dumps(report, ensure_ascii=False, indent=2))
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


if __name__ == "__main__":
    main()
