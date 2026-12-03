"""Exercise independently configured HTTP services against a synthetic local provider server."""

import argparse
import asyncio
import json
import os
import socket
import struct
import sys
import tempfile
from pathlib import Path
from uuid import UUID, uuid4

import httpx
from phase6_network import Client, Server

from app.speech.pcm import PCMFrame, pack_pcm

ROOT = Path(__file__).resolve().parents[1]


async def finish_audio(client):
    for _ in range(200):
        message = await client.receive()
        if message["type"] == "pcm":
            await client.send(
                "audio_ack", {"sequence": message["payload"]["sequence"]}, message["turn_id"]
            )
        assert message["type"] != "error", message.get("payload", {}).get("code")
        if message["type"] == "behavior_plan":
            await client.finish()
            return message
    raise AssertionError("Missing completed provider response")


async def run(output):
    with tempfile.TemporaryDirectory(prefix="mochi-brain-acceptance-") as temporary:
        directory = Path(temporary)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        log = (output / "provider-fixture.log").open("w")
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "uvicorn",
            "evaluation.provider_fixture:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            cwd=ROOT,
            stdout=log,
            stderr=asyncio.subprocess.STDOUT,
            env={**os.environ, "MOCHI_PROVIDER_MODE": "mock"},
        )
        try:
            async with httpx.AsyncClient(trust_env=False) as http:
                for _ in range(100):
                    try:
                        if (await http.get(base + "/metrics")).status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    await asyncio.sleep(0.05)
                else:
                    raise TimeoutError("Provider fixture startup")
                stages = []
                for services in (["asr"], ["tts"], ["asr", "tts"]):
                    tag = "-".join(services)
                    stage = output / tag
                    stage.mkdir()
                    config = directory / f"{tag}.yaml"
                    config.write_text(
                        "provider:\n  mode: llm\n  timeout_s: 5\n"
                        "  max_retries: 0\n  additional_http_services: "
                        + json.dumps(services)
                        + "\n"
                    )
                    env = {"MOCHI_PROVIDER_MODE": "llm", "MOCHI_TTS_VOICE": "fixture-voice"}
                    for name in ("llm", "asr", "tts"):
                        env[f"MOCHI_{name.upper()}_URL"] = base + "/" + name
                        env[f"MOCHI_{name.upper()}_MODEL"] = "fixture-" + name
                        env[f"MOCHI_{name.upper()}_API_KEY"] = "fixture-contract-key"
                    server = Server(str(directory / tag), stage, extra_env=env, config=str(config))
                    await server.start()
                    client = None
                    try:
                        client = await Client(server.base, "standalone-fixture").open(audio=True)
                        if "asr" in services:
                            turn = str(uuid4())
                            await client.send(
                                "voice_input",
                                {
                                    "state": "start",
                                    "codec": "pcm_s16le",
                                    "sample_rate": 16000,
                                    "source": "microphone",
                                },
                                turn,
                            )
                            await client.until("audio_input_status")
                            for index in range(4):
                                await client.ws.send(
                                    pack_pcm(
                                        PCMFrame(
                                            UUID(turn),
                                            index,
                                            index * 60,
                                            struct.pack("<h", 4000) * 960,
                                        )
                                    )
                                )
                            await client.send(
                                "voice_input",
                                {"state": "stop", "codec": "pcm_s16le", "sample_rate": 16000},
                                turn,
                            )
                        else:
                            await client.send(
                                "text_input", {"text": "你好", "speak": True}, str(uuid4())
                            )
                        plan = await finish_audio(client)
                        assert (
                            plan["payload"]["source"] == "api"
                            and "本机协议夹具" in plan["payload"]["text"]
                        )
                        assert bool(client.pcm) == ("tts" in services)
                        stages.append(
                            {"services": services, "passed": True, "pcm_output": bool(client.pcm)}
                        )
                    finally:
                        if client:
                            await client.close()
                        await server.stop()
                metrics = (await http.get(base + "/metrics")).json()
                assert metrics["calls"]["asr"] == 2 and metrics["valid_wav"]
                return {
                    "passed": True,
                    "backend": "synthetic-local-http-fixture",
                    "real_model_tested": False,
                    "independent_services": stages,
                    "metrics": metrics,
                    "hardware_tested": False,
                }
        finally:
            if process.returncode is None:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), 5)
                except TimeoutError:
                    process.kill()
                    await process.wait()
            log.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    result = asyncio.run(run(args.output_dir))
    (args.output_dir / "brain-acceptance.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
