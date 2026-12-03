"""Explicit opt-in live text test; never included in the automatic Mock evaluation suite."""

import argparse
import asyncio
import json
import os
import tempfile
from pathlib import Path
from uuid import uuid4

from phase6_network import Client, Server

from app.local_env import load_private_env

ROOT = Path(__file__).resolve().parents[1]


async def run(env_file, output):
    load_private_env(env_file)
    key = os.environ.get("MOCHI_LLM_API_KEY", "")
    with tempfile.TemporaryDirectory(prefix="mochi-live-llm-") as directory:
        server = Server(
            directory,
            output,
            config="config/llm-local.yaml",
            extra_env={
                "MOCHI_PROVIDER_MODE": "llm",
                "MOCHI_BODY_ENABLED": "false",
                "MOCHI_OWNER_ENABLED": "false",
            },
        )
        await server.start()
        client = None
        try:
            client = await Client(server.base, "live-llm-fixture", receive_timeout=35).open(
                audio=True
            )
            await client.send(
                "text_input",
                {"text": "你好，麻薯。请用一句话打个招呼。", "speak": True},
                str(uuid4()),
            )
            plan = await client.until("behavior_plan")
            snapshot = await client.finish()
            reply = plan["payload"]["text"]
            assert (
                plan["payload"]["source"] == "api"
                and reply.strip()
                and not reply.startswith("[Mock]")
            )
            if key and key in reply:
                raise ValueError("Unexpected credential echo")
            assert snapshot["payload"]["provider_mode"] == "llm"
            assert snapshot["payload"]["provider_calls"] == 1
            assert not client.pcm and not any(m["type"] == "speech_audio" for m in client.messages)
            return {
                "passed": True,
                "model": os.environ.get("MOCHI_LLM_MODEL"),
                "endpoint": os.environ.get("MOCHI_LLM_URL"),
                "transport": "real-loopback-websocket-to-live-https-llm",
                "source": "api",
                "reply": reply[:500],
                "input_tokens": snapshot["payload"]["estimated_input_tokens"],
                "output_tokens": snapshot["payload"]["estimated_output_tokens"],
                "response_ms": snapshot["payload"]["last_response_ms"],
                "provider_calls": 1,
                "voice_configured": False,
                "private_user_data_used": False,
                "hardware_tested": False,
            }
        finally:
            if client:
                await client.close()
            await server.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    try:
        result = asyncio.run(run(args.env_file, args.output_dir))
    except Exception as error:
        result = {
            "passed": False,
            "error_type": type(error).__name__,
            "detail": "Live LLM verification failed; no provider body or credentials recorded",
        }
    (args.output_dir / "llm-live.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
