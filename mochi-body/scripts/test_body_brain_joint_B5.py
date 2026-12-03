#!/usr/bin/env python3
"""B5 / BODY-014 Live Cross-Process Body (body-host/0.1.0) x Brain (0.8.0) WSS Integration Suite.

Starts an isolated ephemeral mochi-brain 0.8.0 instance on 127.0.0.1 using temporary
ECDSA P-256 certificates, a temporary config YAML (provider.mode=mock, simulated=true,
allow_motion_requests=false), and an ephemeral MOCHI_DATA_DIR inside /tmp.
Never modifies ../mochi-brain/, never reads private .env.* files, and never logs keys.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
BRAIN_ROOT = ROOT.parent / "mochi-brain"
BRAIN_CLI = BRAIN_ROOT / ".venv/bin/mochi"
BRAIN_MANIFEST = BRAIN_ROOT / "protocol/body-contract-manifest.json"
OUT_JSON = ROOT / "reports/native_host/joint_brain_080.json"
OUT_MD = ROOT / "reports/B5_body_brain_joint_review.md"

sys.path.insert(0, str(ROOT))
from firmware.body.host.native import NativeBody, ProtocolFault, VERSION as BODY_VERSION  # noqa: E402
from firmware.body.host.wss_client import WssBodyClient  # noqa: E402


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def generate_ephemeral_pki(tmpdir: Path) -> dict[str, Path]:
    """Generate two independent ECDSA P-256 CAs (good & bad) and a server cert for 127.0.0.1."""
    openssl = "/usr/bin/openssl"
    ca_good_key = tmpdir / "ca_good.key"
    ca_good_pem = tmpdir / "ca_good.pem"
    ca_bad_key = tmpdir / "ca_bad.key"
    ca_bad_pem = tmpdir / "ca_bad.pem"
    srv_key = tmpdir / "server.key"
    srv_csr = tmpdir / "server.csr"
    srv_pem = tmpdir / "server.pem"
    ext_cfg = tmpdir / "ext.cnf"
    ext_cfg.write_text(
        "basicConstraints=CA:FALSE\n"
        "keyUsage=digitalSignature,keyEncipherment\n"
        "extendedKeyUsage=serverAuth\n"
        "subjectAltName=IP:127.0.0.1,DNS:localhost\n"
    )
    cmds = [
        [openssl, "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(ca_good_key)],
        [openssl, "req", "-x509", "-new", "-key", str(ca_good_key), "-sha256", "-days", "2",
         "-subj", "/CN=Mochi-Joint-Test-CA-Good", "-out", str(ca_good_pem)],
        [openssl, "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(ca_bad_key)],
        [openssl, "req", "-x509", "-new", "-key", str(ca_bad_key), "-sha256", "-days", "2",
         "-subj", "/CN=Mochi-Joint-Test-CA-Bad", "-out", str(ca_bad_pem)],
        [openssl, "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(srv_key)],
        [openssl, "req", "-new", "-key", str(srv_key), "-subj", "/CN=127.0.0.1", "-out", str(srv_csr)],
        [openssl, "x509", "-req", "-in", str(srv_csr), "-CA", str(ca_good_pem), "-CAkey", str(ca_good_key),
         "-CAcreateserial", "-out", str(srv_pem), "-days", "2", "-sha256", "-extfile", str(ext_cfg)],
    ]
    for cmd in cmds:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return dict(
        ca_good=ca_good_pem,
        ca_bad=ca_bad_pem,
        server_cert=srv_pem,
        server_key=srv_key,
    )


def wait_for_tls_port(port: int, ca_path: Path, proc: subprocess.Popen, timeout_s: float = 15.0) -> None:
    deadline = time.monotonic() + timeout_s
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_verify_locations(cafile=str(ca_path))
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate(timeout=2)
            raise RuntimeError(
                f"Brain process exited early (rc={proc.returncode}): {(err or out)[-600:]}"
            )
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5) as raw:
                with ctx.wrap_socket(raw, server_hostname="127.0.0.1"):
                    return
        except OSError:
            time.sleep(0.15)
    raise RuntimeError(f"Brain TLS server did not become ready on 127.0.0.1:{port} within {timeout_s}s")


async def drain_until(client: WssBodyClient, predicate, *, timeout_s: float = 4.0) -> list[dict]:
    """Read downlink frames via WssBodyClient (which validates schema & sends replies) until predicate holds."""
    captured: list[dict] = []
    orig_handle = client.body.handle

    async def spy_handle(raw):
        if isinstance(raw, str):
            captured.append(json.loads(raw))
        return await orig_handle(raw)

    client.body.handle = spy_handle
    deadline = time.monotonic() + timeout_s
    try:
        while time.monotonic() < deadline:
            if predicate(captured):
                return captured
            rem = max(0.05, deadline - time.monotonic())
            try:
                ok = await asyncio.wait_for(client.receive_once(), timeout=min(0.4, rem))
                if not ok:
                    break
            except asyncio.TimeoutError:
                continue
        return captured
    finally:
        client.body.handle = orig_handle


async def run_joint_scenarios(url: str, ws_plain_url: str, device_id: str, device_key: str,
                              ca_good: Path, ca_bad: Path) -> list[dict]:
    results: list[dict] = []

    def record(case_id: str, title: str, passed: bool, detail: str):
        results.append(dict(id=case_id, title=title, passed=bool(passed), detail=detail))

    # JT-01: Plaintext ws:// rejected locally before any network traffic
    c1 = WssBodyClient(NativeBody(device_id))
    try:
        await c1.connect(ws_plain_url, device_key, cafile=str(ca_good))
        record("JT-01", "Reject plaintext ws:// endpoint", False, "unexpectedly connected")
    except ProtocolFault as exc:
        record("JT-01", "Reject plaintext ws:// endpoint",
               str(exc) == "endpoint_requires_verified_wss_body", f"rejected with {exc}")
    finally:
        await c1.close()

    # JT-02: Untrusted CA rejected during TLS verification against live Brain 0.8.0
    c2 = WssBodyClient(NativeBody(device_id))
    try:
        await c2.connect(url, device_key, cafile=str(ca_bad))
        record("JT-02", "Reject untrusted CA certificate", False, "unexpectedly trusted wrong CA")
    except ProtocolFault as exc:
        record("JT-02", "Reject untrusted CA certificate",
               str(exc) == "certificate_validation_failed", f"rejected with {exc}")
    finally:
        await c2.close()

    # JT-03: Wrong Bearer device key rejected by live Brain 0.8.0
    c3 = WssBodyClient(NativeBody(device_id))
    wrong_key = "wrong_" + secrets.token_urlsafe(32)
    try:
        await c3.connect(url, wrong_key, cafile=str(ca_good))
        record("JT-03", "Reject wrong Bearer device key", False, "unexpectedly accepted wrong key")
    except ProtocolFault as exc:
        record("JT-03", "Reject wrong Bearer device key",
               str(exc) == "wss_connect_failed", f"rejected with {exc}")
    finally:
        await c3.close()

    # Shared live authenticated session for JT-04..JT-07, then reconnect in JT-08
    body = NativeBody(device_id)
    client = WssBodyClient(body)
    try:
        # JT-04: Verified TLS 1.2+ handshake & body-hello binding
        await client.connect(url, device_key, cafile=str(ca_good))
        sess1 = body.session_id
        epoch1 = body.epoch
        ok_hello = (
            sess1 is not None
            and epoch1 == 1
            and body.provider_mode == "mock"
            and body.server_anchor is not None
        )
        record("JT-04", "Verified TLS handshake & body-hello binding", ok_hello,
               f"epoch={epoch1}, provider_mode={body.provider_mode}, session_bound={sess1 is not None}")

        # JT-05: body_status telemetry (null unknowns) + text_input dialogue passing strict schema
        await client.send(body.status())
        t1 = str(uuid.uuid4())
        await client.send(body.text_input("你好，Mochi", turn=t1))
        frames_t1 = await drain_until(
            client,
            lambda fs: any(f.get("type") == "text_delta" and f.get("turn_id") == t1 for f in fs)
            and any(f.get("type") == "behavior_plan" and f.get("turn_id") == t1 for f in fs),
            timeout_s=5.0,
        )
        types_t1 = sorted({f.get("type") for f in frames_t1})
        has_provider_services = any(
            "provider_services" in (f.get("payload") or {}).get("device", {})
            for f in frames_t1 if f.get("type") == "device_snapshot"
        )
        text_items = [w for w in body.ports.items if w.kind == "text_delta" and w.turn_id == t1]
        ok_t1 = (
            "text_delta" in types_t1
            and "behavior_plan" in types_t1
            and len(text_items) == 1
            and len(text_items[0].value.strip()) > 0
            and not has_provider_services
        )
        record("JT-05", "body_status + text_input dialogue (strict additionalProperties:false)", ok_t1,
               f"frames={len(frames_t1)}, types={types_t1}, text_chars={len(text_items[0].value) if text_items else 0}, "
               f"provider_services_leaked={has_provider_services}")

        # JT-06: Motion intent ("摇摇尾巴") must emit zero actions when actions=[] & allow_motion_requests=false
        await client.send(body.status())
        t2 = str(uuid.uuid4())
        await client.send(body.text_input("摇摇尾巴", turn=t2))
        frames_t2 = await drain_until(
            client,
            lambda fs: any(f.get("type") == "behavior_plan" and f.get("turn_id") == t2 for f in fs),
            timeout_s=5.0,
        )
        action_frames = [f for f in frames_t2 if f.get("type") == "action"]
        ok_t2 = (
            len(action_frames) == 0
            and len(body.local_requests) == 0
            and any(f.get("type") == "behavior_plan" and f.get("turn_id") == t2 for f in frames_t2)
        )
        record("JT-06", "Motion intent blocked (actions=[], physical_actions=0)", ok_t2,
               f"action_frames={len(action_frames)}, local_motion_requests={len(body.local_requests)}")

        # JT-07: Turn interrupt -> Brain emits cancel -> Body clears queue & sends cancel_ack -> barrier released
        await client.send(body.status())
        t3a = str(uuid.uuid4())
        t3b = str(uuid.uuid4())
        await client.send(body.text_input("请慢慢给我讲一个关于小猫和星星的故事吧", turn=t3a))
        # Send t3b immediately back-to-back while t3a is still active in Brain's reply_task
        await client.send(body.text_input("先停一下，告诉我现在开心吗", turn=t3b))
        frames_t3 = await drain_until(
            client,
            lambda fs: any(f.get("type") == "cancel" and f.get("turn_id") == t3a for f in fs)
            and any(
                f.get("type") == "device_snapshot"
                and not f.get("payload", {}).get("device", {}).get("awaiting_cancel_ack", False)
                for f in fs[next((i for i, x in enumerate(fs) if x.get("type") == "cancel"), len(fs)):]
            ),
            timeout_s=5.0,
        )
        cancel_frames = [f for f in frames_t3 if f.get("type") == "cancel" and f.get("turn_id") == t3a]
        # After cancel_ack barrier is released, send fresh turn t3c to confirm clean recovery
        t3c = str(uuid.uuid4())
        await client.send(body.text_input("好的，我们继续聊聊吧", turn=t3c))
        frames_t3c = await drain_until(
            client,
            lambda fs: any(f.get("type") == "behavior_plan" and f.get("turn_id") == t3c for f in fs),
            timeout_s=5.0,
        )
        t3a_residual = [w for w in body.ports.items if w.turn_id == t3a]
        ok_t3 = (
            len(cancel_frames) >= 1
            and t3a in body.closed_turns
            and len(body.cancel_cache) >= 1
            and len(t3a_residual) == 0
            and any(f.get("type") == "behavior_plan" and f.get("turn_id") == t3c for f in frames_t3c)
        )
        record("JT-07", "Turn interrupt cancel -> local stop -> cancel_ack barrier -> recovery", ok_t3,
               f"cancel_received={len(cancel_frames)}, cancel_acks_cached={len(body.cancel_cache)}, "
               f"t3a_residual_items={len(t3a_residual)}, post_cancel_turn_ok={any(f.get('type')=='behavior_plan' and f.get('turn_id')==t3c for f in frames_t3c)}")

        # JT-08: Clean disconnect & reconnect -> new session_id, session_epoch 1->2, local queues wiped
        await client.close()
        queue_after_close = len(body.ports.items)
        await client.connect(url, device_key, cafile=str(ca_good))
        sess2 = body.session_id
        epoch2 = body.epoch
        await client.send(body.status())
        t4 = str(uuid.uuid4())
        await client.send(body.text_input("重连测试", turn=t4))
        frames_t4 = await drain_until(
            client,
            lambda fs: any(f.get("type") == "behavior_plan" and f.get("turn_id") == t4 for f in fs),
            timeout_s=5.0,
        )
        ok_t4 = (
            queue_after_close == 0
            and sess2 is not None
            and sess2 != sess1
            and epoch2 == epoch1 + 1
            and any(f.get("type") == "behavior_plan" and f.get("turn_id") == t4 for f in frames_t4)
        )
        record("JT-08", "Disconnect & reconnect fresh session_id + epoch++ + zero replay", ok_t4,
               f"queue_cleared_on_close={queue_after_close==0}, session_changed={sess2!=sess1}, "
               f"epoch={epoch1}->{epoch2}, post_reconnect_turn_ok={any(f.get('type')=='behavior_plan' and f.get('turn_id')==t4 for f in frames_t4)}")
    finally:
        await client.close()

    return results


def write_report(record: dict) -> None:
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")

    lines = [
        "# B5 Body × Brain 0.8.0 跨进程 WSS 联调验证报告 · BODY-014 · 2026-11-30",
        "",
        f"**结论：`{record['status']}`（{record['passed']}/{record['total']} 项跨进程 WSS 场景通过，物理动作计数 `physical_actions = 0`，双方协议草案与安全门约束严格保持未放松）。**",
        "",
        "本测试由 `mochi-body` 侧独立脚本 [test_body_brain_joint_B5.py](../scripts/test_body_brain_joint_B5.py) 发起，在不修改 `../mochi-brain/` 任何文件、不读取私有 `.env.*` 密钥的前提下，使用临时 ECDSA P-256 自签 CA/服务端证书与隔离 `MOCHI_DATA_DIR` 启动真实 `mochi-brain 0.8.0` 进程，并调用 `mochi-body` 宿主机参考客户端 [wss_client.py](../firmware/body/host/wss_client.py) + [native.py](../firmware/body/host/native.py) 完成真实跨进程 TLS 1.2+ `/ws/body` 联调。",
        "",
        "## 双端版本与契约指纹（分别独立记录）",
        "",
        "| 侧别 | 版本 / 标识 | 契约 / 源码指纹 |",
        "|---|---|---|",
        f"| **Body 宿主机客户端** | `{record['body']['version']}` | 固定参考契约 `protocol/brain_073_reference/manifest.json` SHA256 `{record['body']['reference_manifest_sha256'][:16]}...` |",
        f"| **Brain 服务端（只读调用）** | `mochi-brain {record['brain']['version']}` | `contract_revision` `{record['brain']['contract_revision'][:24]}...` |",
        f"| **传输安全配置** | `TLS 1.2+` · `ECDSA P-256` · `wss://127.0.0.1:<ephemeral>/ws/body` | 严格证书校验 + `Authorization: Bearer` + `Device-Id` + `Client-Id`（无 Origin / 无 query） |",
        "",
        "## 跨进程联调场景实测矩阵（原始 JSON 见 [joint_brain_080.json](native_host/joint_brain_080.json)）",
        "",
        "| 编号 | 场景 | 结果 | 实测细节 |",
        "|---|---|---|---|",
    ]
    for c in record["cases"]:
        lines.append(f"| `{c['id']}` | {c['title']} | **{'PASS' if c['passed'] else 'FAIL'}** | `{c['detail']}` |")
    lines += [
        "",
        "## 显式工程边界与未闭合项",
        "",
        "- **软件联调而非实机验收**：本轮使用 `provider.mode = mock`、`simulated = true`、`hardware_verified = false`、`actions = []`；`physical_actions = 0`、`safety_approval = false`、`protocol_frozen = false`、`joint_confirmation = false` 均原样保留。",
        "- **独立统计口径**：不将 `mochi-brain` 自身单元测试计入 `mochi-body` 验收基数。",
        "- **ESP32-S3 真机链路**：固件侧已完成 `esp_brain_wss.hpp`（基于 ESP-IDF `esp-tls` + `mbedtls` + `cJSON` 的 RFC 6455 WSS/信封/取消屏障适配，见 [esp_brain_wss.hpp](../firmware/esp32s3_app/main/esp_brain_wss.hpp)），待真机板卡到位后在局域网 `wss://<Mac-LAN-IP>:8443/ws/body` 上配合 SNTP 对时与 ECDSA P-256 CA 完成 `B7` 实机联调。",
        "",
    ]
    OUT_MD.write_text("\n".join(lines))


def main() -> None:
    assert BRAIN_CLI.is_file(), f"Missing mochi-brain CLI at {BRAIN_CLI}"
    assert BRAIN_MANIFEST.is_file(), f"Missing mochi-brain manifest at {BRAIN_MANIFEST}"
    brain_manifest = json.loads(BRAIN_MANIFEST.read_text(encoding="utf-8"))

    device_id = "body:mochi-joint-001"
    ephemeral_key = "mk_" + secrets.token_urlsafe(36)  # 51 ASCII chars, ephemeral in memory only
    port = pick_free_port()

    with tempfile.TemporaryDirectory(prefix="mochi_joint_b5_") as tmp_str:
        tmpdir = Path(tmp_str)
        pki = generate_ephemeral_pki(tmpdir)
        data_dir = tmpdir / "brain_data"
        data_dir.mkdir(parents=True, exist_ok=True)
        cfg_path = tmpdir / "body_joint_mock.yaml"
        cfg_path.write_text(
            "log_level: WARNING\n"
            f"data_dir: {data_dir}\n"
            "provider:\n"
            "  mode: mock\n"
            "body:\n"
            "  enabled: true\n"
            "  allow_motion_requests: false\n"
            "  simulated: true\n"
            "  telemetry_timeout_s: 5\n"
            "  cancel_timeout_s: 2\n"
        )
        env = dict(os.environ)
        env["MOCHI_BODY_KEYS"] = json.dumps({device_id: ephemeral_key})
        env["MOCHI_DATA_DIR"] = str(data_dir)
        # Ensure we never inherit any external LLM keys
        for k in list(env.keys()):
            if "LLM" in k or "OPENAI" in k or "DASHSCOPE" in k or "QWEN" in k:
                env.pop(k, None)

        proc = subprocess.Popen(
            [
                str(BRAIN_CLI),
                "serve",
                "--config",
                str(cfg_path),
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--tls-cert",
                str(pki["server_cert"]),
                "--tls-key",
                str(pki["server_key"]),
            ],
            cwd=str(BRAIN_ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            wait_for_tls_port(port, pki["ca_good"], proc, timeout_s=15.0)
            wss_url = f"wss://127.0.0.1:{port}/ws/body"
            ws_url = f"ws://127.0.0.1:{port}/ws/body"
            cases = asyncio.run(
                run_joint_scenarios(wss_url, ws_url, device_id, ephemeral_key, pki["ca_good"], pki["ca_bad"])
            )
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3)

    passed = sum(1 for c in cases if c["passed"])
    total = len(cases)
    record = dict(
        revision="B5-JOINT-080",
        date="2026-11-30",
        status="PASS" if passed == total else "FAIL",
        passed=passed,
        total=total,
        body=dict(
            version=BODY_VERSION,
            reference_manifest_sha256=sha256_file(ROOT / "protocol/brain_073_reference/manifest.json"),
            native_py_sha256=sha256_file(ROOT / "firmware/body/host/native.py"),
            wss_client_py_sha256=sha256_file(ROOT / "firmware/body/host/wss_client.py"),
        ),
        brain=dict(
            version=brain_manifest.get("brain_version"),
            contract_revision=brain_manifest.get("contract_revision"),
            envelope=brain_manifest.get("envelope"),
            native_profile=brain_manifest.get("native_profile"),
            peer_modified=False,
        ),
        safety_invariants=dict(
            simulated=True,
            hardware_verified=False,
            physical_actions=0,
            allow_motion_requests=False,
            provider_mode="mock",
            protocol_frozen=False,
            joint_confirmation=False,
            asr_tts_tested=False,
        ),
        cases=cases,
    )
    write_report(record)
    print(json.dumps(dict(status=record["status"], passed=passed, total=total,
                          body=BODY_VERSION, brain=brain_manifest.get("brain_version"))))
    raise SystemExit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
