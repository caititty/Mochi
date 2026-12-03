"""Real TCP HTTP + WebSocket regression, using a short-lived local child server."""

import asyncio
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
from websockets.asyncio.client import connect


async def verify(base: str):
    async with httpx.AsyncClient(base_url=base, trust_env=False) as client:
        page = await client.get("/")
        assert page.status_code == 200 and "Mochi" in page.text
        health = (await client.get("/health")).json()
        assert health["phase"] >= 2
        ticket = (await client.post("/api/device-session", json={"device_id": "wire-smoke"})).json()
        async with connect(base.replace("http", "ws") + "/ws/device", origin=base) as ws:
            await ws.send(json.dumps({"type": "hello", **ticket}))
            assert json.loads(await ws.recv())["type"] == "hello"
            count = 0

            async def until(kind, predicate=lambda _: True):
                nonlocal count
                for _ in range(100):
                    frame = json.loads(await asyncio.wait_for(ws.recv(), 2))
                    count += 1
                    if frame["type"] == kind and predicate(frame):
                        return frame
                raise AssertionError("Missing expected frame")

            async def send(kind, payload, turn=None):
                await ws.send(
                    json.dumps(
                        {
                            "protocol_version": "0.1-draft",
                            "device_id": ticket["device_id"],
                            "session_id": ticket["session_id"],
                            "turn_id": turn,
                            "message_id": str(uuid4()),
                            "timestamp": datetime.now(UTC).isoformat(),
                            "type": kind,
                            "payload": payload,
                        }
                    )
                )

            await until("device_snapshot")
            await send("touch", {"area": "back"}, str(uuid4()))
            assert (await until("expression"))["payload"]["name"] == "smile"
            snapshot = await until("device_snapshot")
            assert snapshot["payload"]["provider_calls"] == 0
            turn = str(uuid4())
            await send("text_input", {"text": "Phase 2 wire fixture"}, turn)
            reply = await until("behavior_plan")
            assert reply["turn_id"] == turn and reply["simulated"]
            await until("device_snapshot", lambda m: m["payload"]["active_turn"] is None)
            action_turn = str(uuid4())
            await send("action_request", {"name": "wag_tail"}, action_turn)
            action = await until("action")
            await send(
                "action_result",
                {"command_id": action["message_id"], "status": "completed"},
                action_turn,
            )
            await until("trace", lambda m: m["payload"]["stage"] == "action_completed")
            await send("temperature_status", {"celsius": 50})
            await until("device_snapshot", lambda m: m["payload"]["safety_stop"])
            await send("text_input", {"text": "blocked fixture"}, str(uuid4()))
            assert (await until("error"))["payload"]["code"] == "device_unavailable"
            return {
                "page_http_status": page.status_code,
                "health": health,
                "websocket": "passed",
                "received_frames": count,
                "checks": [
                    "handshake",
                    "touch_without_llm",
                    "text_turn_roundtrip",
                    "action_acknowledgement",
                    "safety_stop_rejection",
                ],
                "simulated_models": True,
            }


def main(verify_fn=verify, name="phase2"):
    root = Path(__file__).resolve().parents[1]
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    with (
        tempfile.TemporaryDirectory(prefix="mochi-evaluation-") as data_dir,
        (root / f"evaluation/{name}-server.log").open("w") as log,
    ):
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "app.cli",
                "serve",
                "--port",
                str(port),
                "--config",
                "config/default.yaml",
            ],
            cwd=root,
            env={
                **os.environ,
                "MOCHI_DATA_DIR": data_dir,
                "MOCHI_PROVIDER_MODE": "mock",
                "MOCHI_BODY_ENABLED": "false",
                "MOCHI_OWNER_ENABLED": "false",
            },
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            with httpx.Client(trust_env=False, timeout=0.5) as client:
                for _ in range(100):
                    if process.poll() is not None:
                        raise RuntimeError("Server exited; inspect evaluation/phase2-server.log")
                    try:
                        if client.get(base + "/health").status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(0.05)
                else:
                    raise RuntimeError("Server startup timed out")
            report = asyncio.run(verify_fn(base))
            (root / f"evaluation/{name}-smoke.json").write_text(
                json.dumps(report, indent=2, ensure_ascii=False) + "\n"
            )
            print(json.dumps(report, indent=2, ensure_ascii=False))
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


if __name__ == "__main__":
    main()
