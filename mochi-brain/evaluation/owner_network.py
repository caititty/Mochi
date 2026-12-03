"""Owner CLI/HTTP and native Body share durable data over real loopback TCP."""

import argparse
import asyncio
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

import httpx
from phase6_network import Server
from phase7_network import IDENTITY, BodyClient

ROOT = Path(__file__).resolve().parents[1]


async def verify(server, directory, device_key, owner_key, other_key):
    async with httpx.AsyncClient(base_url=server.base, trust_env=False) as http:

        async def request(data, identity=IDENTITY, key=owner_key):
            response = await http.post(
                f"/api/owner/{identity}/library",
                headers={"Authorization": "Bearer " + key},
                json=data,
            )
            assert response.status_code == 200, response.status_code
            return response.json()["data"]

        # Works before a physical/native session exists, without attaching a fake device.
        memory = await request({"op": "memory_add", "key": "饮料", "content": "我喜欢抹茶"})
        await request({"op": "memory_decide", "id": memory["id"], "revision": 1, "confirm": True})
        assert not (await request({"op": "memory_list"}, "body:another-device", other_key))["items"]
        denied = await http.post(
            f"/api/owner/{IDENTITY}/library",
            headers={"Authorization": "Bearer " + device_key},
            json={"op": "memory_list"},
        )
        assert denied.status_code == 401
        doc = await http.post(
            f"/api/owner/{IDENTITY}/import",
            headers={
                "Authorization": "Bearer " + owner_key,
                "X-Document-Name": quote("设备笔记.md"),
            },
            content="麻薯的充电接口是 USB-C。".encode(),
        )
        assert doc.status_code == 200
        document = doc.json()["data"]
        # Invoke the actual installed CLI subprocess; secrets only enter its environment.
        payload = Path(directory) / "list.json"
        payload.write_text('{"op":"memory_list"}')
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "app.cli",
            "owner",
            "--device-id",
            IDENTITY,
            "--port",
            str(server.port),
            "--request",
            str(payload),
            cwd=ROOT,
            env={**os.environ, "MOCHI_OWNER_KEYS": json.dumps({IDENTITY: owner_key})},
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), 30)
        assert process.returncode == 0 and not stderr
        assert json.loads(stdout)["data"]["items"][0]["status"] == "confirmed"
        assert owner_key.encode() not in stdout + stderr
        body = await BodyClient(server.base, device_key).open()
        try:
            await body.send("text_input", {"text": "记忆：抹茶"}, str(uuid4()))
            answer = await body.until("behavior_plan")
            await body.finish()
            assert "抹茶" in answer["payload"]["text"]
            await body.send("text_input", {"text": "知识库：麻薯的充电接口"}, str(uuid4()))
            answer = await body.until("behavior_plan")
            await body.finish()
            assert "USB-C" in answer["payload"]["text"]
            await body.send("text_input", {"text": "陪我说说话", "speak": True}, str(uuid4()))
            await body.until("pcm")
            await request({"op": "document_delete", "id": document["id"], "version": 1})
            cancel = await body.until("cancel")
            await body.acknowledge_cancel(cancel)
            await body.send("text_input", {"text": "知识库：麻薯的充电接口"}, str(uuid4()))
            answer = await body.until("behavior_plan")
            await body.finish()
            assert "USB-C" not in answer["payload"]["text"]
        finally:
            await body.close()
        await server.stop()
        await server.start()
        restored = (await request({"op": "memory_list"}))["items"]
        assert len(restored) == 1 and restored[0]["status"] == "confirmed"
        assert not (await request({"op": "document_list"}))["items"]
        fresh = await BodyClient(server.base, device_key).open()
        try:
            await fresh.send("text_input", {"text": "记忆：抹茶"}, str(uuid4()))
            answer = await fresh.until("behavior_plan")
            await fresh.finish()
            assert "抹茶" in answer["payload"]["text"]
        finally:
            await fresh.close()
    return {
        "passed": True,
        "transport": "real-loopback-tcp",
        "mode": "mock",
        "offline_owner_management": True,
        "owner_device_key_separation": True,
        "cross_device_isolation": True,
        "real_cli_subprocess": True,
        "native_memory_and_knowledge": True,
        "active_reply_revocation": True,
        "restart_persistence": True,
        "hardware_tested": False,
        "protocol_frozen": False,
    }


async def run(output):
    device_key, owner_key, other_key = (secrets.token_urlsafe(32) for _ in range(3))
    with tempfile.TemporaryDirectory(prefix="mochi-owner-network-") as directory:
        server = Server(
            directory,
            output,
            extra_env={
                "MOCHI_BODY_ENABLED": "true",
                "MOCHI_BODY_ALLOW_MOTION": "true",
                "MOCHI_BODY_SIMULATED": "true",
                "MOCHI_BODY_KEYS": json.dumps({IDENTITY: device_key}),
                "MOCHI_OWNER_ENABLED": "true",
                "MOCHI_OWNER_KEYS": json.dumps(
                    {IDENTITY: owner_key, "body:another-device": other_key}
                ),
            },
        )
        await server.start()
        try:
            return await verify(server, directory, device_key, owner_key, other_key)
        finally:
            await server.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    result = asyncio.run(run(args.output_dir))
    (args.output_dir / "owner-network.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
