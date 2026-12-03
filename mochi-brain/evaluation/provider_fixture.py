"""Loopback-only synthetic provider contracts, used by the offline acceptance suite."""

import asyncio
import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

app = FastAPI()
counts = {"llm": 0, "asr": 0, "tts": 0}
valid_wav = False


def authorized(request):
    return (
        request.client
        and request.client.host == "127.0.0.1"
        and request.headers.get("authorization") == "Bearer fixture-contract-key"
    )


@app.get("/metrics")
async def metrics():
    return {"calls": counts, "valid_wav": valid_wav, "synthetic": True}


@app.post("/llm")
async def llm(request: Request):
    if not authorized(request):
        return JSONResponse({"error": "fixture authentication failed"}, status_code=401)
    payload = await request.json()
    assert payload["model"] == "fixture-llm" and payload["stream"] is True
    counts["llm"] += 1

    async def stream():
        for word in ("测试接口收到文字。", "这是本机协议夹具。"):
            yield "data: " + json.dumps({"choices": [{"delta": {"content": word}}]}) + "\n\n"
            await asyncio.sleep(0.001)
        yield 'data: {"choices":[],"usage":{"prompt_tokens":32,"completion_tokens":16}}\n\n'
        yield "data: [DONE]\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/asr")
async def asr(request: Request):
    global valid_wav
    if not authorized(request):
        return JSONResponse({"error": "fixture authentication failed"}, status_code=401)
    body = await request.body()
    valid_wav = b"RIFF" in body and b"WAVE" in body and b"fixture-asr" in body
    assert valid_wav
    counts["asr"] += 1
    return {"text": "你好麻薯，这是语音接口夹具"}


@app.post("/tts")
async def tts(request: Request):
    if not authorized(request):
        return JSONResponse({"error": "fixture authentication failed"}, status_code=401)
    payload = await request.json()
    assert (
        payload["model"] == "fixture-tts"
        and payload["voice"] == "fixture-voice"
        and payload["response_format"] == "pcm"
    )
    counts["tts"] += 1
    return Response(b"\0" * 1920, media_type="audio/pcm")
