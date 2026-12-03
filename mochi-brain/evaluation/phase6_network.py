"""Real loopback transport and process-restart tests; never uses real model endpoints."""

import argparse
import asyncio
import json
import os
import socket
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
from phase3_smoke import verify as verify_speech
from phase4_smoke import verify as verify_companion
from phase5_smoke import verify as verify_library
from websockets.asyncio.client import connect

from app.speech.pcm import unpack_pcm

ROOT = Path(__file__).resolve().parents[1]


class Server:
    def __init__(
        self, directory, output, extra_env=None, extra_args=None, tls_context=None, config=None
    ):
        self.extra_env = extra_env or {}
        self.extra_args = extra_args or []
        self.tls_context = tls_context
        self.config = config or "config/default.yaml"
        self.directory, self.output = directory, output
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.base = f"{'https' if tls_context else 'http'}://127.0.0.1:{self.port}"
        self.process = None
        self.log = None
        self.starts = 0

    async def start(self):
        self.starts += 1
        self.log = (self.output / f"server-{self.starts}.log").open("w")
        self.process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "app.cli",
            "serve",
            "--port",
            str(self.port),
            "--config",
            self.config,
            *self.extra_args,
            cwd=ROOT,
            env={
                **os.environ,
                "MOCHI_DATA_DIR": self.directory,
                "MOCHI_PROVIDER_MODE": "mock",
                "MOCHI_BODY_ENABLED": "false",
                "MOCHI_OWNER_ENABLED": "false",
                **self.extra_env,
            },
            stdout=self.log,
            stderr=asyncio.subprocess.STDOUT,
        )
        try:
            async with httpx.AsyncClient(
                trust_env=False, timeout=0.5, verify=self.tls_context or True
            ) as client:
                for _ in range(100):
                    if self.process.returncode is not None:
                        raise RuntimeError("Local evaluation server exited")
                    try:
                        response = await client.get(self.base + "/health")
                        if response.status_code == 200:
                            assert response.json()["provider_mode"] == self.extra_env.get(
                                "MOCHI_PROVIDER_MODE", "mock"
                            )
                            return
                    except httpx.TransportError:
                        pass
                    await asyncio.sleep(0.05)
            raise TimeoutError("Local evaluation server startup deadline")
        except BaseException:
            await self.stop()
            raise

    async def stop(self):
        if self.process and self.process.returncode is None:
            self.process.terminate()
            try:
                await asyncio.wait_for(self.process.wait(), 5)
            except TimeoutError:
                self.process.kill()
                await self.process.wait()
        if self.log:
            self.log.close()


class Client:
    def __init__(self, base, owner, tls_context=None, receive_timeout=4):
        self.receive_timeout = receive_timeout
        self.base, self.owner = base, owner
        self.tls_context = tls_context
        self.ws = None
        self.messages = []
        self.pcm = []

    async def open(self, audio=False):
        async with httpx.AsyncClient(
            base_url=self.base, trust_env=False, verify=self.tls_context or True
        ) as client:
            for _ in range(100):
                response = await client.post("/api/device-session", json={"device_id": self.owner})
                if response.status_code == 200:
                    break
                assert response.status_code == 409
                await asyncio.sleep(0.02)
            assert response.status_code == 200
            self.ticket = response.json()
        self.ws = await connect(
            self.base.replace("http", "ws") + "/ws/device",
            origin=self.base,
            proxy=None,
            **({"ssl": self.tls_context} if self.tls_context else {}),
        )
        await self.ws.send(
            json.dumps(
                {
                    "type": "hello",
                    **self.ticket,
                    **({"audio_envelope": "mochi-pcm-v1"} if audio else {}),
                }
            )
        )
        hello = await self.until("hello")
        self.capability = hello["library_token"]
        await self.until("device_snapshot")
        return self

    async def close(self):
        if self.ws:
            await self.ws.close()

    async def send(self, kind, payload, turn=None):
        identity = str(uuid4())
        await self.ws.send(
            json.dumps(
                {
                    "protocol_version": "0.1-draft",
                    "device_id": self.owner,
                    "session_id": self.ticket["session_id"],
                    "turn_id": turn,
                    "message_id": identity,
                    "timestamp": datetime.now(UTC).isoformat(),
                    "type": kind,
                    "payload": payload,
                }
            )
        )
        return identity

    async def receive(self):
        raw = await asyncio.wait_for(self.ws.recv(), self.receive_timeout)
        if isinstance(raw, bytes):
            pcm = unpack_pcm(raw)
            self.pcm.append(pcm)
            message = {
                "type": "pcm",
                "turn_id": str(pcm.turn_id),
                "payload": {"sequence": pcm.sequence},
            }
        else:
            message = json.loads(raw)
        self.messages.append(message)
        return message

    async def until(self, kind, predicate=lambda _: True):
        for _ in range(200):
            message = await self.receive()
            if message["type"] == kind and predicate(message):
                return message
            assert message["type"] != "error", message.get("payload", {}).get("code")
        raise AssertionError("Expected network event missing")

    async def request(self, payload):
        identity = await self.send("library_request", payload)
        return (
            await self.until("library_result", lambda m: m["payload"]["request_id"] == identity)
        )["payload"]["data"]

    async def finish(self):
        return await self.until("device_snapshot", lambda m: m["payload"]["active_turn"] is None)


async def voice_interrupts(base):
    client = await Client(base, "phase6-voice").open(audio=True)
    try:
        for index in range(3):
            turn = str(uuid4())
            await client.send("text_input", {"text": f"真实网络打断{index}", "speak": True}, turn)
            await client.until("pcm")
            await client.send("interrupt", {"reason": "user"}, turn)
            await client.until("cancel", lambda m, current=turn: m["turn_id"] == current)
            cut = len(client.messages)
            await client.finish()
            follow = str(uuid4())
            await client.send("text_input", {"text": "现在几点"}, follow)
            reply = await client.until("behavior_plan")
            assert reply["turn_id"] == follow and "北京时间" in reply["payload"]["text"]
            await client.finish()
            assert not any(
                message["type"] in {"pcm", "behavior_plan"} and message["turn_id"] == turn
                for message in client.messages[cut:]
            )
        history = (await client.request({"op": "history_list"}))["items"]
        assert sum(item["turn_count"] for item in history) == 3
        return {
            "passed": True,
            "interrupted_turns": 3,
            "stale_output_after_cancel": 0,
            "completed_saved_turns": 3,
        }
    finally:
        await client.close()


async def concurrent_devices(base):
    async def worker(index):
        client = await Client(base, f"phase6-load-{index}").open()
        try:
            for number in range(8):
                turn = str(uuid4())
                await client.send("text_input", {"text": f"设备{index}的第{number}轮"}, turn)
                reply = await client.until("behavior_plan")
                assert reply["turn_id"] == turn and reply["device_id"] == client.owner
                await client.finish()
            return len([m for m in client.messages if m["type"] == "behavior_plan"])
        finally:
            await client.close()

    counts = await asyncio.gather(*(worker(index) for index in range(4)))
    assert counts == [8] * 4
    return {"passed": True, "devices": 4, "completed_turns": sum(counts), "cross_device_replies": 0}


async def reconnect_and_safety(base):
    old = await Client(base, "phase6-reconnect").open()
    old_session = old.ticket["session_id"]
    await old.send("text_input", {"text": "等待断线"}, str(uuid4()))
    await old.until("trace", lambda m: m["payload"]["stage"] == "provider_started")
    await old.close()
    new = await Client(base, "phase6-reconnect").open()
    try:
        assert new.ticket["session_id"] != old_session
        await new.ws.send("{")
        assert (await new.until("error"))["payload"]["code"] == "invalid_message"
        await new.send("ping", {})
        await new.until("pong")
        await new.send("text_input", {"text": "安全停止测试"}, str(uuid4()))
        await new.until("trace", lambda m: m["payload"]["stage"] == "provider_started")
        await new.send("temperature_status", {"celsius": 50})
        await new.until("cancel")
        await new.until("device_snapshot", lambda m: m["payload"]["safety_stop"])
        await new.send("action_request", {"name": "nod"}, str(uuid4()))
        assert (await new.until("error"))["payload"]["code"] == "device_unavailable"
        await new.send("temperature_status", {"celsius": 28})
        await new.until("device_snapshot", lambda m: m["payload"]["temperature_c"] == 28)
        await new.send("device_status", {"connected": True, "safety_stop": False})
        await new.until("device_snapshot", lambda m: not m["payload"]["safety_stop"])
        await new.send("text_input", {"text": "现在几点"}, str(uuid4()))
        await new.until("behavior_plan")
        return {
            "passed": True,
            "checks": [
                "disconnect_cancels",
                "new_session",
                "malformed_recovery",
                "safety_cancels",
                "motion_rejected",
                "explicit_safety_reset",
            ],
        }
    finally:
        await new.close()


async def prepare_restart(base):
    client = await Client(base, "phase6-durable").open()
    try:
        item = await client.request(
            {"op": "memory_add", "key": "演示", "content": "重启后保留薄荷绿"}
        )
        await client.request(
            {"op": "memory_decide", "id": item["id"], "revision": 1, "confirm": True}
        )
        document = await client.request(
            {
                "op": "document_import",
                "name": "restart.txt",
                "text": "restart fixture uses local SQLite storage",
            }
        )
        return {
            "memory": item["id"],
            "document": document["id"],
            "session": client.ticket["session_id"],
            "capability": client.capability,
        }
    finally:
        await client.close()


async def verify_restart(base, identities):
    client = await Client(base, "phase6-durable").open()
    try:
        assert client.ticket["session_id"] != identities["session"]
        assert (await client.request({"op": "memory_search", "query": "薄荷绿"}))["items"][0][
            "id"
        ] == identities["memory"]
        answer = await client.request({"op": "knowledge_query", "query": "restart SQLite"})
        assert answer["sources"][0]["document_id"] == identities["document"]
        async with httpx.AsyncClient(base_url=base, trust_env=False) as http:
            denied = await http.post(
                "/api/library/import",
                content=b"not used",
                headers={
                    "Authorization": "Bearer " + identities["capability"],
                    "X-Session-ID": identities["session"],
                    "X-Document-Name": "old.txt",
                },
            )
            assert denied.status_code == 401
        return {
            "passed": True,
            "checks": [
                "process_restart",
                "confirmed_memory_restored",
                "document_index_restored",
                "old_capability_revoked",
            ],
        }
    finally:
        await client.close()


async def run(output):
    with tempfile.TemporaryDirectory(prefix="mochi-phase6-network-") as directory:
        server = Server(directory, output)
        await server.start()
        try:
            report = {
                "mode": "mock",
                "transport": "real-loopback-tcp",
                "previous_contracts": {
                    "speech": await verify_speech(server.base),
                    "companion": await verify_companion(server.base),
                    "library": await verify_library(server.base),
                },
                "voice_interrupts": await voice_interrupts(server.base),
                "concurrent_devices": await concurrent_devices(server.base),
                "reconnect_safety": await reconnect_and_safety(server.base),
            }
            identities = await prepare_restart(server.base)
            await server.stop()
            await server.start()
            report["restart"] = await verify_restart(server.base, identities)
            report["passed"] = True
            report["limits"] = [
                "Synthetic silent PCM, no acoustic benchmark",
                "Mock inference only; no paid API",
            ]
            return report
        finally:
            await server.stop()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    result = asyncio.run(run(args.output_dir))
    (args.output_dir / "network.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )
    print(
        json.dumps(
            {
                "passed": result["passed"],
                "restart": result["restart"],
                "concurrency": result["concurrent_devices"],
                "voice": result["voice_interrupts"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
