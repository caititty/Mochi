"""Verified loopback HTTPS/WSS using temporary CA/leaf certificates, never system trust."""

import argparse
import asyncio
import json
import os
import secrets
import ssl
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

import httpx
from phase6_network import Client, Server
from phase7_network import IDENTITY, BodyClient
from tls_fixtures import make_certificates
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

from app.transport import client_context

ROOT = Path(__file__).resolve().parents[1]


async def rejected_certificate(uri, context, **options):
    try:
        async with connect(uri, ssl=context, proxy=None, open_timeout=2, **options):
            raise AssertionError("Untrusted certificate or hostname was accepted")
    except ssl.SSLCertVerificationError:
        return True


async def rejected_plaintext(port):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    try:
        writer.write(b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        await writer.drain()
        try:
            data = await asyncio.wait_for(reader.read(256), 2)
        except ConnectionResetError:
            data = b""
        assert not data, "TLS listener returned an unencrypted HTTP response"
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except ConnectionResetError:
            pass
    return True


async def cli_request(server, directory, owner_key, ca=None):
    payload = directory / "request.json"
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
        *(["--tls-ca", str(ca)] if ca else ["--https"]),
        cwd=ROOT,
        env={**os.environ, "MOCHI_OWNER_KEYS": json.dumps({IDENTITY: owner_key})},
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        output, error = await asyncio.wait_for(process.communicate(), 30)
    except BaseException:
        if process.returncode is None:
            process.kill()
            await process.wait()
        raise
    assert owner_key.encode() not in output + error
    if ca is None:
        assert process.returncode == 1 and not output
        assert b"Cannot reach local owner service" in error
    else:
        assert process.returncode == 0 and not error
        assert json.loads(output)["data"]["items"][0]["status"] == "confirmed"


async def verify(server, directory, certificates, wrong_ca, device_key, owner_key):
    uri = server.base.replace("https", "wss") + "/ws/body"
    report = {
        "untrusted_ca_rejected": await rejected_certificate(uri, client_context(wrong_ca)),
        "hostname_mismatch_rejected": await rejected_certificate(
            uri, server.tls_context, server_hostname="unlisted.invalid"
        ),
        "plaintext_rejected": await rejected_plaintext(server.port),
    }
    async with httpx.AsyncClient(
        base_url=server.base, verify=server.tls_context, trust_env=False, follow_redirects=False
    ) as http:

        async def library(payload):
            response = await http.post(
                f"/api/owner/{IDENTITY}/library",
                json=payload,
                headers={
                    "Authorization": "Bearer " + owner_key,
                    "X-Forwarded-For": "192.0.2.1",
                    "X-Forwarded-Proto": "http",
                },
            )
            assert response.status_code == 200, response.status_code
            return response.json()["data"]

        health = await http.get("/health")
        assert health.status_code == 200 and health.json()["provider_mode"] == "mock"
        memory = await library({"op": "memory_add", "key": "饮料", "content": "我喜欢抹茶"})
        await library({"op": "memory_decide", "id": memory["id"], "revision": 1, "confirm": True})
        report["https_owner_and_forwarded_headers_ignored"] = True
    try:
        async with connect(
            uri,
            ssl=server.tls_context,
            proxy=None,
            additional_headers={
                "Authorization": "Bearer wrong",
                "Device-Id": IDENTITY,
                "Client-Id": str(uuid4()),
            },
        ):
            raise AssertionError("WSS bypassed device authentication")
    except InvalidStatus as error:
        assert error.response.status_code == 403
        report["wss_still_requires_device_key"] = True
    virtual = await Client(server.base, "tls-virtual", tls_context=server.tls_context).open()
    body = await BodyClient(server.base, device_key, tls_context=server.tls_context).open()
    original = body.ticket["session_id"]
    try:
        ssl_object = body.ws.transport.get_extra_info("ssl_object")
        assert ssl_object is not None and ssl_object.version() in {"TLSv1.2", "TLSv1.3"}
        report["negotiated_tls"] = ssl_object.version()
        report["cipher"] = ssl_object.cipher()[0]
        await virtual.send("text_input", {"text": "你好"}, str(uuid4()))
        await virtual.until("behavior_plan")
        await virtual.finish()
        report["virtual_wss_roundtrip"] = True
        await body.send("text_input", {"text": "记忆：抹茶"}, str(uuid4()))
        answer = await body.until("behavior_plan")
        await body.finish()
        assert "抹茶" in answer["payload"]["text"]
        await body.send("text_input", {"text": "你好", "speak": True}, str(uuid4()))
        await body.until("behavior_plan")
        await body.finish()
        assert body.pcm and all(len(frame.data) <= 640 for frame in body.pcm)
        report["native_wss_pcm_and_playback_ack"] = True
        await cli_request(server, directory, owner_key, certificates.ca)
        await cli_request(server, directory, owner_key)
        report["cli_explicit_ca_succeeds_system_trust_rejects_test_ca"] = True
    finally:
        await virtual.close()
        await body.close()
    await server.stop()
    await server.start()
    fresh = await BodyClient(server.base, device_key, tls_context=server.tls_context).open()
    try:
        assert fresh.ticket["session_id"] != original
        await fresh.send("text_input", {"text": "记忆：抹茶"}, str(uuid4()))
        answer = await fresh.until("behavior_plan")
        await fresh.finish()
        assert "抹茶" in answer["payload"]["text"]
        report["verified_wss_restart_and_data_persistence"] = True
    finally:
        await fresh.close()
    return {
        **report,
        "passed": True,
        "transport": "real-loopback-tls",
        "mode": "mock",
        "python_openssl": ssl.OPENSSL_VERSION,
        "system_trust_modified": False,
        "remote_deployment_tested": False,
        "hardware_tested": False,
        "protocol_frozen": False,
    }


async def run(output):
    with tempfile.TemporaryDirectory(prefix="mochi-wss-evaluation-") as temporary:
        directory = Path(temporary)
        certificates = await asyncio.to_thread(make_certificates, directory / "pki")
        wrong = await asyncio.to_thread(make_certificates, directory / "wrong-pki")
        device_key, owner_key = (secrets.token_urlsafe(32) for _ in range(2))
        server = Server(
            str(directory / "data"),
            output,
            tls_context=client_context(certificates.ca),
            extra_args=["--tls-cert", str(certificates.cert), "--tls-key", str(certificates.key)],
            extra_env={
                "MOCHI_BODY_ENABLED": "true",
                "MOCHI_BODY_ALLOW_MOTION": "true",
                "MOCHI_BODY_SIMULATED": "true",
                "MOCHI_BODY_KEYS": json.dumps({IDENTITY: device_key}),
                "MOCHI_OWNER_ENABLED": "true",
                "MOCHI_OWNER_KEYS": json.dumps({IDENTITY: owner_key}),
            },
        )
        await server.start()
        try:
            return await verify(server, directory, certificates, wrong.ca, device_key, owner_key)
        finally:
            await server.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    result = asyncio.run(run(args.output_dir))
    (args.output_dir / "wss-network.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
