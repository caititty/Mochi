#!/usr/bin/env python3
"""
Mochi Real Hardware USB <-> Mochi Brain (0.8.0) Live Voice & Expression Bridge.

Runs completely on your Mac without modifying ../mochi-brain/ or leaking secrets:
  1. Connects to ESP32-S3 over USB serial (460800 baud framed binary packets).
  2. Connects to Mochi Brain /ws/body over verified TLS WSS (auto-starts serve_body_lan.py if needed).
  3. Supports BOTH:
     - Holding Mochi's Head Touch (GPIO 4) to record voice via INMP441 -> macOS Chinese ASR -> Brain LLM
     - Typing any text directly in this terminal -> Brain LLM
  4. Converts Brain's real LLM Chinese reply into 16kHz s16le PCM via macOS native TTS (Tingting)
     and streams it straight to your physical Mochi's MAX98357 + 2831 speaker while animating
     Mochi's 2.4" screen (Listening -> Thinking -> Speaking with moving mouth -> Emotion)!
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import glob
import json
import os
import secrets
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import wave
from pathlib import Path
from typing import Dict, Optional

BODY_ROOT = Path(__file__).resolve().parent.parent
# Reuse pure-Python pyserial bundled in local ESP-IDF env if not in active venv
_idf_sp = BODY_ROOT / "tools/espressif/python_env/idf5.4_py3.13_env/lib/python3.13/site-packages"
if _idf_sp.is_dir() and str(_idf_sp) not in sys.path:
    sys.path.append(str(_idf_sp))

import serial
import websockets

BRAIN_ROOT = BODY_ROOT.parent / "mochi-brain"
WHISPER_CLI = Path("/opt/homebrew/bin/whisper-cli")
WHISPER_MODEL = BODY_ROOT / "tools" / "whisper" / "ggml-base.bin"
EDGE_TTS_BIN = BODY_ROOT / "tools" / "tts_venv" / "bin" / "edge-tts"

MAGIC = b"\xAA\x55"
PKT_EVT_PTT_START = 0x01
PKT_AUDIO_UP_PCM = 0x02
PKT_EVT_PTT_STOP = 0x03
PKT_EVT_TOUCH_SHORT = 0x04
PKT_EVT_HEARTBEAT = 0x05

PKT_CMD_SET_MOOD = 0x10
PKT_AUDIO_DOWN_START = 0x11
PKT_AUDIO_DOWN_PCM = 0x12
PKT_AUDIO_DOWN_STOP = 0x13
PKT_CMD_PING = 0x14

MOOD_ID = {
    "calm": 0,
    "neutral": 0,
    "happy": 1,
    "gentle": 1,
    "playful": 2,
    "dizzy": 3,
    "surprised": 4,
    "curious": 4,
    "sleepy": 5,
    "listening": 6,
    "thinking": 7,
    "speaking": 8,
}


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


def parse_env_file(path: Path) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def find_esp_port(explicit: Optional[str]) -> str:
    if explicit:
        return explicit
    cands = sorted(glob.glob("/dev/cu.usbmodem*")) + sorted(glob.glob("/dev/cu.usbserial*")) + sorted(glob.glob("/dev/cu.wchusbserial*"))
    if not cands:
        raise RuntimeError("未检测到 ESP32-S3 串口，请确认 Type-C 数据线已插好。")
    return cands[0]


def tcp_open(host: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def ensure_brain_running(host: str, port: int, mode: str) -> Optional[subprocess.Popen]:
    if tcp_open(host, port):
        print(f"🧠 已检测到运行中的 Mochi Brain: wss://{host}:{port}/ws/body")
        return None
    py = BRAIN_ROOT / ".venv/bin/python"
    script = BRAIN_ROOT / "scripts/serve_body_lan.py"
    if not py.is_file() or not script.is_file():
        raise RuntimeError(f"未找到 Mochi Brain 启动脚本: {script}")
    print(f"🚀 正在后台启动 Mochi Brain ({mode} 模式) -> wss://{host}:{port}/ws/body ...")
    proc = subprocess.Popen(
        [str(py), str(script), "--mode", mode, "--host", host, "--port", str(port)],
        cwd=str(BRAIN_ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    deadline = time.time() + 15.0
    while time.time() < deadline:
        if proc.poll() is not None:
            err = (proc.stderr.read() or b"").decode("utf-8", errors="replace")
            raise RuntimeError(f"Mochi Brain 启动失败:\n{err}")
        if tcp_open(host, port):
            print("✅ Mochi Brain 已就绪！")
            return proc
        time.sleep(0.25)
    proc.terminate()
    raise RuntimeError("等待 Mochi Brain 启动超时。")


EMOTION_PROSODY = {
    "happy": ("+8%", "+6Hz"),
    "playful": ("+10%", "+8Hz"),
    "surprised": ("+10%", "+10Hz"),
    "curious": ("+6%", "+6Hz"),
    "gentle": ("+0%", "+3Hz"),
    "calm": ("+3%", "+3Hz"),
    "thinking": ("+0%", "+2Hz"),
    "sleepy": ("-10%", "-2Hz"),
}


def synthesize_tts_pcm_16k(
    text: str,
    voice: str = "zh-CN-XiaoyiNeural",
    rate: int = 195,
    emotion: str = "calm",
) -> bytes:
    """Use expressive Neural edge-tts (with emotion-aware pitch/rate), falling back to macOS say if offline."""
    import re
    cleaned = re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf]+", "", text).strip().replace("\n", "，")
    if not cleaned:
        return b""
    with tempfile.TemporaryDirectory(prefix="mochi_tts_") as td:
        wav_path = os.path.join(td, "reply.wav")
        if EDGE_TTS_BIN.is_file() and "Neural" in voice:
            mp3_path = os.path.join(td, "reply.mp3")
            e_rate, e_pitch = EMOTION_PROSODY.get(emotion.lower(), ("+3%", "+3Hz"))
            res = subprocess.run(
                [
                    str(EDGE_TTS_BIN),
                    "--voice", voice,
                    f"--rate={e_rate}",
                    f"--pitch={e_pitch}",
                    "--text", cleaned,
                    "--write-media", mp3_path,
                ],
                capture_output=True,
                text=True,
                timeout=20,
            )
            if res.returncode == 0 and Path(mp3_path).is_file() and Path(mp3_path).stat().st_size > 100:
                subprocess.run(
                    ["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", mp3_path, wav_path],
                    check=True,
                )
                with wave.open(wav_path, "rb") as wf:
                    return wf.readframes(wf.getnframes())
            print("⚠️ Neural TTS 暂时不可用，自动回退到本地语音。", flush=True)

        aiff_path = os.path.join(td, "reply.aiff")
        fallback_voice = "Tingting" if "Neural" in voice else voice
        subprocess.run(["say", "-v", fallback_voice, "-r", str(rate), "-o", aiff_path, cleaned], check=True)
        subprocess.run(
            ["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", aiff_path, wav_path],
            check=True,
        )
        with wave.open(wav_path, "rb") as wf:
            return wf.readframes(wf.getnframes())


def transcribe_wav_zh(wav_path: Path) -> Optional[str]:
    if not WHISPER_CLI.is_file() or not WHISPER_MODEL.is_file():
        print("⚠️ 未找到本地 whisper-cli 或模型文件。", flush=True)
        return None
    res = subprocess.run(
        [
            str(WHISPER_CLI),
            "-m", str(WHISPER_MODEL),
            "-l", "zh",
            "--prompt", "以下是关于宠物麻薯Mochi的简体中文普通话对话。",
            "-nt",
            "-np",
            "-f", str(wav_path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if res.returncode == 0:
        lines = [
            ln.strip()
            for ln in res.stdout.splitlines()
            if ln.strip() and not ln.strip().startswith("read_audio_data:")
        ]
        text = "".join(lines).strip()
        # Strip bracketed Whisper noise tags like [空白_音频] / (静音) / [音乐]
        import re
        text = re.sub(r"[\[\(（【][^\]\)）】]{1,24}[\]\)）】]", "", text).strip()
        if text and "以下是关于宠物麻薯" not in text:
            return text
        print("⚠️ 刚刚没有听清说话声，请靠近 INMP441 麦克风再说一遍哦～", flush=True)
        return None
    err = (res.stderr or "").strip()
    print(f"⚠️ 本地语音识别失败: {err[:160]}", flush=True)
    return None


class EspUsbLink:
    def __init__(self, port: str, baud: int = 460800):
        self.ser = serial.Serial(port, baud, timeout=0.05)
        self.write_lock = threading.Lock()
        self.running = True
        self._rx_queue: Optional[asyncio.Queue] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def start_reader(self, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue):
        self._loop = loop
        self._rx_queue = queue
        t = threading.Thread(target=self._reader_loop, daemon=True)
        t.start()

    def send_pkt(self, pkt_type: int, payload: bytes = b""):
        hdr = MAGIC + struct.pack("<BH", pkt_type, len(payload))
        with self.write_lock:
            self.ser.write(hdr + payload)

    def set_mood(self, mood_name: str):
        mid = MOOD_ID.get(mood_name.lower(), 0)
        self.send_pkt(PKT_CMD_SET_MOOD, bytes([mid]))

    async def stream_tts_pcm(self, pcm: bytes):
        if not pcm:
            return
        self.send_pkt(PKT_AUDIO_DOWN_START)
        # 640 bytes = 20ms of 16kHz 16-bit mono PCM; pace at ~17.5ms so ESP32 ringbuf stays smoothly fed
        chunk = 640
        for off in range(0, len(pcm), chunk):
            self.send_pkt(PKT_AUDIO_DOWN_PCM, pcm[off : off + chunk])
            await asyncio.sleep(0.0175)
        # Wait briefly for tail audio to finish playing through I2S
        await asyncio.sleep(0.25)
        self.send_pkt(PKT_AUDIO_DOWN_STOP)

    def _read_exact(self, n: int) -> Optional[bytes]:
        buf = bytearray()
        while len(buf) < n and self.running:
            chunk = self.ser.read(n - len(buf))
            if chunk:
                buf.extend(chunk)
            elif not buf:
                return None
        return bytes(buf) if len(buf) == n else None

    def _reader_loop(self):
        while self.running:
            try:
                b = self.ser.read(1)
            except Exception:
                break
            if b != b"\xAA":
                continue
            try:
                b2 = self.ser.read(1)
            except Exception:
                break
            if b2 != b"\x55":
                continue
            try:
                hdr = self._read_exact(3)
            except Exception:
                break
            if not hdr:
                continue
            pkt_type, length = struct.unpack("<BH", hdr)
            if length > 2048:
                continue
            try:
                payload = self._read_exact(length) if length > 0 else b""
            except Exception:
                break
            if payload is None:
                continue
            if self._loop and self._rx_queue:
                self._loop.call_soon_threadsafe(self._rx_queue.put_nowait, (pkt_type, payload))

    def close(self):
        self.running = False
        try:
            self.ser.close()
        except Exception:
            pass


async def run_bridge(args: argparse.Namespace):
    info_path = BRAIN_ROOT / "certs/body-lan/connection-info.json"
    env_path = BRAIN_ROOT / "certs/body-lan/device-client.env"
    ca_path = BRAIN_ROOT / "certs/body-lan/ca.pem"
    if not info_path.is_file() or not env_path.is_file() or not ca_path.is_file():
        raise RuntimeError("未找到 Mochi Brain LAN 证书或凭据配置 (mochi-brain/certs/body-lan/)。")

    info = json.loads(info_path.read_text(encoding="utf-8"))
    creds = parse_env_file(env_path)
    host = args.host or "127.0.0.1"
    port = args.port or int(info["port"])
    device_id = creds.get("MOCHI_DEVICE_ID") or info.get("device_id") or "body:mochi-001"
    device_key = (
        creds.get("MOCHI_BODY_DEVICE_KEY")
        or creds.get("MOCHI_DEVICE_KEY")
        or creds.get("MOCHI_BODY_KEY")
    )
    if not device_key:
        raise RuntimeError("device-client.env 中未找到设备密钥。")

    brain_proc = ensure_brain_running(host, port, args.mode)
    esp_port = find_esp_port(args.serial)
    print(f"🔌 已连接真机 ESP32-S3: {esp_port} (460800 baud)")
    usb = EspUsbLink(esp_port, 460800)

    loop = asyncio.get_running_loop()
    esp_q: asyncio.Queue = asyncio.Queue()
    usb.start_reader(loop, esp_q)
    usb.send_pkt(PKT_CMD_PING)

    ssl_ctx = ssl.create_default_context(cafile=str(ca_path))
    ws_url = f"wss://{host}:{port}/ws/body"
    client_uuid = str(uuid.uuid4())
    boot_nonce = secrets.token_hex(16)
    session_nonce = secrets.token_hex(16)
    session_epoch = 1
    t0 = time.monotonic()

    try:
        async with websockets.connect(
            ws_url,
            ssl=ssl_ctx,
            additional_headers={
                "Authorization": f"Bearer {device_key}",
                "Device-Id": device_id,
                "Client-Id": client_uuid,
            },
            origin=None,
            open_timeout=8,
        ) as ws:
            hello = {
                "type": "hello",
                "protocol_version": "0.1-draft",
                "transport_profile": "mochi-body-v1-draft",
                "device_id": device_id,
                "firmware_version": "mochi-body-esp32s3/0.4-desktop-kit",
                "body_context": {
                    "boot_nonce": boot_nonce,
                    "session_nonce": session_nonce,
                    "session_epoch": session_epoch,
                },
                "capabilities": {
                    "actions": [],
                    "expressions": ["neutral"],
                    "input_text": True,
                    "touch_areas": ["head"],
                    "audio_envelope": None,
                    "input_pcm": False,
                    "output_sample_rates": [],
                    "max_action_ms": 2000,
                    "max_intensity": 0,
                    "max_json_bytes": 16384,
                    "max_pcm_bytes": 1920,
                    "cancel_ack": True,
                },
            }
            await ws.send(json.dumps(hello))
            srv_hello = json.loads(await asyncio.wait_for(ws.recv(), timeout=8))
            session_id = srv_hello["session_id"]
            provider_mode = srv_hello.get("provider_mode", "unknown")
            print(f"✅ 已安全握手 Mochi Brain! session={session_id[:8]}... provider={provider_mode}")

            def wrap(msg_type: str, payload: dict, turn_id: Optional[str] = None) -> str:
                return json.dumps({
                    "protocol_version": "0.1-draft",
                    "device_id": device_id,
                    "session_id": session_id,
                    "turn_id": turn_id,
                    "message_id": str(uuid.uuid4()),
                    "timestamp": utc_now_iso(),
                    "type": msg_type,
                    "payload": payload,
                })

            async def send_status(dev_state: str = "idle"):
                payload = {
                    "boot_nonce": boot_nonce,
                    "session_nonce": session_nonce,
                    "session_epoch": session_epoch,
                    "protocol_version": "body-mgmt/0.2-draft",
                    "uptime_ms": int((time.monotonic() - t0) * 1000),
                    "battery": {"soc_percent": None, "charging_state": "unknown", "temperature_C": None, "sample_age_ms": None},
                    "core_temperature_C": None,
                    "core_sample_age_ms": None,
                    "wifi": {"state": "connected", "rssi_dbm": -45, "profile_type": "home"},
                    "lte": {"state": "not_present", "rat": None, "rssi_dbm": None, "rsrp_dbm": None, "rsrq_db": None, "sinr_db": None},
                    "active_transport": "wifi",
                    "device_state": dev_state,
                    "requested_volume_percent": 65,
                    "applied_volume_percent": 65,
                    "requested_brightness_percent": 85,
                    "applied_brightness_percent": 85,
                    "firmware_version": "mochi-body-esp32s3/0.4-desktop-kit",
                    "safety_latched": False,
                    "safety_events": [],
                    "safety_events_dropped": 0,
                    "action": {"state": "idle", "source": None, "seq": None, "command_id": None},
                    "simulated": True,
                }
                await ws.send(wrap("body_status", payload, None))

            await send_status("idle")

            active_turns: Dict[str, dict] = {}
            speak_lock = asyncio.Lock()
            say_once_done = asyncio.Event()

            async def ask_brain(user_text: str, *, _retried: bool = False):
                text = user_text.strip()
                if not text:
                    return
                turn_id = str(uuid.uuid4())
                active_turns[turn_id] = {
                    "chunks": [],
                    "emotion": "happy",
                    "spoken": False,
                    "orig_text": text,
                    "retried": _retried,
                }
                if not _retried:
                    print(f"\n🧑 你说: {text}", flush=True)
                usb.set_mood("thinking")
                await ws.send(wrap("text_input", {"text": text}, turn_id))

            async def speak_reply(reply_text: str, emotion: str):
                async with speak_lock:
                    print(f"🍡 Mochi ({emotion}): {reply_text}", flush=True)
                    pcm = await asyncio.to_thread(synthesize_tts_pcm_16k, reply_text, args.voice, args.rate, emotion)
                    await usb.stream_tts_pcm(pcm)
                    usb.set_mood(emotion)
                    say_once_done.set()

            async def ws_receiver():
                async for raw in ws:
                    if isinstance(raw, bytes):
                        continue
                    msg = json.loads(raw)
                    mtype = msg.get("type")
                    tid = msg.get("turn_id")
                    pl = msg.get("payload") or {}
                    if mtype == "cancel" and tid:
                        ack = {
                            "cancel_id": msg["message_id"],
                            "scope": pl.get("scope", "turn"),
                            "command_id": pl.get("command_id"),
                        }
                        await ws.send(wrap("cancel_ack", ack, tid))
                        active_turns.pop(tid, None)
                    elif mtype == "action":
                        res = {"command_id": msg["message_id"], "status": "rejected"}
                        await ws.send(wrap("action_result", res, tid))
                    elif mtype == "text_delta" and tid in active_turns:
                        active_turns[tid]["chunks"].append(pl.get("text", ""))
                    elif mtype == "behavior_plan" and tid in active_turns:
                        info_t = active_turns[tid]
                        if pl.get("emotion"):
                            info_t["emotion"] = pl["emotion"]
                        reply = (pl.get("text") or "").strip() or "".join(info_t["chunks"]).strip()
                        if reply == "当前设备暂不支持执行这个动作。" and not info_t["retried"]:
                            info_t["spoken"] = True
                            asyncio.create_task(
                                ask_brain(f"请只用温暖可爱的一两句话回复我，不要做身体动作：{info_t['orig_text']}", _retried=True)
                            )
                        elif reply and not info_t["spoken"]:
                            info_t["spoken"] = True
                            asyncio.create_task(speak_reply(reply, info_t["emotion"]))
                    elif mtype == "error":
                        code = pl.get("code", "")
                        if code != "action_unavailable":
                            print(f"⚠️ Brain 返回错误: {pl}")
                            usb.set_mood("calm")
                            say_once_done.set()

            async def esp_handler():
                ptt_pcm = bytearray()
                while True:
                    pkt_type, payload = await esp_q.get()
                    if pkt_type == PKT_EVT_PTT_START:
                        ptt_pcm.clear()
                        print("\n🎤 [长按摸头中] Mochi 正在通过 INMP441 听你说话，说完松手...")
                    elif pkt_type == PKT_AUDIO_UP_PCM:
                        ptt_pcm.extend(payload)
                    elif pkt_type == PKT_EVT_PTT_STOP:
                        dur_s = len(ptt_pcm) / (16000.0 * 2.0)
                        print(f"🛑 [松手结束] 已录制 {dur_s:.2f} 秒，正在转文字发给 Mochi Brain...")
                        if dur_s < 0.35:
                            usb.set_mood("calm")
                            continue
                        wav_path = Path(tempfile.gettempdir()) / "mochi_ptt.wav"
                        with wave.open(str(wav_path), "wb") as wf:
                            wf.setnchannels(1)
                            wf.setsampwidth(2)
                            wf.setframerate(16000)
                            wf.writeframes(bytes(ptt_pcm))
                        text = await asyncio.to_thread(transcribe_wav_zh, wav_path)
                        if text:
                            await ask_brain(text)
                        else:
                            usb.set_mood("calm")
                    elif pkt_type == PKT_EVT_TOUCH_SHORT:
                        area = "头顶" if (payload and payload[0] == 0) else "肚子"
                        print(f"👆 [轻摸{area}] Mochi 开心回应啦！")
                    elif pkt_type == PKT_EVT_HEARTBEAT:
                        pass

            async def heartbeat_loop():
                while True:
                    await asyncio.sleep(3.0)
                    await send_status("idle")

            async def stdin_loop():
                if not sys.stdin.isatty():
                    return
                print("\n========================================================")
                print("🎉 Mochi 真机 × Mochi Brain 语音联调已联通！")
                print("• 玩法 1：长按【摸头触摸板】对着麦克风说话，松手听 Mochi 开口回答！")
                print("• 玩法 2：直接在这里打字回车，Mochi 立刻用桌上小喇叭亲口回复你！")
                print("• 轻摸一下【头顶/肚子】依然保留撒娇大笑；按 Ctrl+C 退出。")
                print("========================================================\n")
                while True:
                    line = await asyncio.to_thread(sys.stdin.readline)
                    if not line:
                        break
                    await ask_brain(line)

            tasks = [
                asyncio.create_task(ws_receiver()),
                asyncio.create_task(esp_handler()),
                asyncio.create_task(heartbeat_loop()),
            ]
            if args.say_once:
                await ask_brain(args.say_once)
                try:
                    await asyncio.wait_for(say_once_done.wait(), timeout=35.0)
                except asyncio.TimeoutError:
                    print("⚠️ 等待回复超时。")
            else:
                tasks.append(asyncio.create_task(stdin_loop()))
                await asyncio.gather(*tasks)
            for t in tasks:
                t.cancel()
    finally:
        usb.close()
        if brain_proc is not None:
            brain_proc.terminate()
            try:
                brain_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                brain_proc.kill()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", help="ESP32-S3 serial port (auto-detected if omitted)")
    parser.add_argument("--mode", choices=["llm", "mock"], default="llm", help="Mochi Brain provider mode")
    parser.add_argument("--host", help="Override Brain host IP")
    parser.add_argument("--port", type=int, help="Override Brain WSS port")
    parser.add_argument(
        "--voice",
        default="zh-CN-XiaoyiNeural",
        help="TTS voice (zh-CN-XiaoyiNeural / zh-CN-XiaoxiaoNeural / zh-TW-HsiaoChenNeural / Tingting)",
    )
    parser.add_argument("--rate", type=int, default=195, help="macOS say speech rate")
    parser.add_argument("--say-once", help="Send one test message, play reply on Mochi, then exit")
    args = parser.parse_args()
    try:
        asyncio.run(run_bridge(args))
    except KeyboardInterrupt:
        print("\n👋 已断开 Mochi Brain 联调桥接。")


if __name__ == "__main__":
    main()
