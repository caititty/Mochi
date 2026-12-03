"""Synthetic native Body client over real loopback TCP; no firmware or motors."""

import argparse
import asyncio
import json
import secrets
import tempfile
from pathlib import Path
from uuid import uuid4

import httpx
from phase6_network import Client, Server
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus

ROOT = Path(__file__).resolve().parents[1]
IDENTITY = "body:fixture-001"


def fixture(name):
    return json.loads((ROOT / name).read_text())


def telemetry():
    data = fixture("protocol/body-reference/status.example.json")
    data["battery"].update(
        soc_percent=80, charging_state="not_charging", temperature_C=28, sample_age_ms=0
    )
    data.update(core_temperature_C=30, core_sample_age_ms=0, active_transport="wifi")
    return data


class BodyClient(Client):
    def __init__(self, base, key, tls_context=None):
        super().__init__(base, IDENTITY, tls_context=tls_context)
        self.key = key

    async def open(self):
        headers = {
            "Authorization": "Bearer " + self.key,
            "Device-Id": self.owner,
            "Client-Id": str(uuid4()),
        }
        self.ws = await connect(
            self.base.replace("http", "ws") + "/ws/body",
            additional_headers=headers,
            proxy=None,
            **({"ssl": self.tls_context} if self.tls_context else {}),
        )
        await self.ws.send(json.dumps(fixture("evaluation/fixtures/body-hello.json")))
        self.ticket = await self.until("hello")
        assert "library_token" not in self.ticket and not self.ticket["hardware_verified"]
        snapshot = await self.until("device_snapshot")
        assert snapshot["payload"]["battery_percent"] is None
        await self.send("body_status", telemetry())
        await self.until("device_snapshot", lambda m: m["payload"]["device"]["motion_allowed"])
        return self

    async def receive(self):
        message = await super().receive()
        if message["type"] == "pcm":
            assert len(self.pcm[-1].data) <= 640
            await self.send(
                "audio_ack", {"sequence": message["payload"]["sequence"]}, message["turn_id"]
            )
        return message

    async def acknowledge_cancel(self, cancel):
        await self.send(
            "cancel_ack",
            {
                "cancel_id": cancel["message_id"],
                "scope": cancel["payload"]["scope"],
                "command_id": cancel["payload"]["command_id"],
            },
            cancel["turn_id"],
        )
        await self.until(
            "device_snapshot", lambda m: not m["payload"]["device"]["awaiting_cancel_ack"]
        )


async def verify(base, key):
    async with httpx.AsyncClient(base_url=base, trust_env=False) as http:
        denied = await http.post("/api/device-session", json={"device_id": IDENTITY})
        assert denied.status_code == 403
    try:
        async with connect(
            base.replace("http", "ws") + "/ws/body",
            additional_headers={
                "Authorization": "Bearer wrong",
                "Device-Id": IDENTITY,
                "Client-Id": str(uuid4()),
            },
        ):
            raise AssertionError("Bad key accepted")
    except InvalidStatus as error:
        assert error.response.status_code == 403
    client = await BodyClient(base, key).open()
    simulator = await Client(base, "phase7-regression").open()
    old_session = client.ticket["session_id"]
    try:
        await client.send("text_input", {"text": "你好", "speak": True}, str(uuid4()))
        await client.until("behavior_plan")
        await client.finish()
        assert client.pcm
        await asyncio.sleep(1.05)  # Fresh 30/s credit window after playback ACKs.
        await client.send("library_request", {"op": "memory_list"})
        await client.until("error", lambda m: m["payload"]["code"] == "unsupported_event")
        turn = str(uuid4())
        await client.send("text_input", {"text": "摇尾巴"}, turn)
        action = await client.until("action")
        await client.until("behavior_plan")
        await client.finish()
        assert action["payload"]["duration_ms"] <= 1200 and action["payload"]["intensity"] <= 0.3
        await client.send("text_input", {"text": "你好"}, str(uuid4()))
        cancel = await client.until("cancel")
        await client.until("error", lambda m: m["payload"]["code"] == "cancellation_pending")
        await client.acknowledge_cancel(cancel)
        await client.send("text_input", {"text": "现在几点"}, str(uuid4()))
        await client.until("behavior_plan")
        await client.finish()
        await simulator.send("text_input", {"text": "你好"}, str(uuid4()))
        await simulator.until("behavior_plan")
        await simulator.finish()
        # New action, then withhold ACK: hard connection close, no implicit retry/replay.
        await client.send("text_input", {"text": "摇尾巴"}, str(uuid4()))
        await client.until("action")
        await client.until("behavior_plan")
        await client.finish()
        await client.send("text_input", {"text": "你好"}, str(uuid4()))
        await client.until("cancel")
        await client.until("error", lambda m: m["payload"]["code"] == "cancellation_pending")
        try:
            while True:
                await client.receive()
        except ConnectionClosed as error:
            assert error.rcvd.code == 1011
    finally:
        await client.close()
        await simulator.close()
    fresh = await BodyClient(base, key).open()
    try:
        assert fresh.ticket["session_id"] != old_session
        data = telemetry()
        data["session_epoch"] = 2
        await fresh.send("body_status", data)
        await fresh.until("error", lambda m: m["payload"]["code"] == "body_session_changed")
        try:
            while True:
                await fresh.receive()
        except ConnectionClosed as error:
            assert error.rcvd.code == 1008
    finally:
        await fresh.close()
    return {
        "passed": True,
        "transport": "real-loopback-tcp",
        "mode": "mock",
        "native_auth": True,
        "reserved_identity": True,
        "pcm_bounded_and_acked": True,
        "capability_clamping": True,
        "cancel_ack_barrier": True,
        "cancel_timeout_disconnect": True,
        "new_session_on_reconnect": True,
        "context_change_disconnect": True,
        "virtual_device_regression": True,
        "hardware_tested": False,
        "protocol_frozen": False,
    }


async def run(output):
    key = secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory(prefix="mochi-phase7-network-") as directory:
        server = Server(
            directory,
            output,
            extra_env={
                "MOCHI_BODY_ENABLED": "true",
                "MOCHI_BODY_KEYS": json.dumps({IDENTITY: key}),
                "MOCHI_BODY_ALLOW_MOTION": "true",
                "MOCHI_BODY_SIMULATED": "true",
            },
        )
        await server.start()
        try:
            return await verify(server.base, key)
        finally:
            await server.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    result = asyncio.run(run(args.output_dir))
    (args.output_dir / "body-network.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
