"""Disposable real TCP memory/document roundtrip. All model capabilities remain Mock."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import quote
from uuid import uuid4

import httpx
import pymupdf
from phase2_smoke import main
from websockets.asyncio.client import connect


async def verify(base):
    owner = "phase5-" + uuid4().hex[:8]
    frames = 0
    async with httpx.AsyncClient(base_url=base, trust_env=False) as client:
        health = (await client.get("/health")).json()
        assert health["phase"] >= 5 and health["provider_mode"] == "mock"
        assert (await client.get("/")).status_code == 200
        ticket = (await client.post("/api/device-session", json={"device_id": owner})).json()

        async def send(ws, kind, payload, turn=None):
            identity = str(uuid4())
            await ws.send(
                json.dumps(
                    {
                        "protocol_version": "0.1-draft",
                        "device_id": owner,
                        "session_id": ticket["session_id"],
                        "turn_id": turn,
                        "message_id": identity,
                        "timestamp": datetime.now(UTC).isoformat(),
                        "type": kind,
                        "payload": payload,
                    }
                )
            )
            return identity

        async def until(ws, kind, predicate=lambda _: True):
            nonlocal frames
            for _ in range(150):
                message = json.loads(await asyncio.wait_for(ws.recv(), 4))
                frames += 1
                assert message["type"] != "error", message
                if message["type"] == kind and predicate(message):
                    return message
            raise AssertionError("Missing library result")

        async def request(ws, payload):
            identity = await send(ws, "library_request", payload)
            return (
                await until(ws, "library_result", lambda m: m["payload"]["request_id"] == identity)
            )["payload"]["data"]

        url = base.replace("http", "ws") + "/ws/device"
        async with connect(url, origin=base) as ws:
            await ws.send(json.dumps({"type": "hello", **ticket}))
            hello = await until(ws, "hello")
            await until(ws, "device_snapshot")
            await send(ws, "text_input", {"text": "我喜欢薄荷绿"}, str(uuid4()))
            await until(ws, "behavior_plan")
            await until(ws, "device_snapshot", lambda m: m["payload"]["active_turn"] is None)
            item = (await request(ws, {"op": "memory_list"}))["items"][0]
            assert item["status"] == "candidate"
            await request(
                ws, {"op": "memory_decide", "id": item["id"], "revision": 1, "confirm": True}
            )
            memory = (await request(ws, {"op": "memory_search", "query": "薄荷绿"}))["items"]
            assert memory[0]["id"] == item["id"]
            with pymupdf.open() as document:
                document.new_page().insert_text(
                    (72, 72), "Mochi memory is stored locally in SQLite."
                )
                raw = document.tobytes()
            upload = await client.post(
                "/api/library/import",
                content=raw,
                headers={
                    "Authorization": "Bearer " + hello["library_token"],
                    "X-Session-ID": ticket["session_id"],
                    "X-Document-Name": quote("local-notes.pdf"),
                },
            )
            assert upload.status_code == 200
            created = (
                await until(
                    ws,
                    "library_result",
                    lambda m: m["payload"]["request_id"] == upload.json()["request_id"],
                )
            )["payload"]["data"]
            answer = await request(
                ws, {"op": "knowledge_query", "query": "Mochi memory", "rerank": True}
            )
            assert answer["sources"] and answer["mode"] == "local-extract"
            citation = answer["sources"][0]["id"]
            assert (await request(ws, {"op": "document_read", "citation": citation}))[
                "name"
            ] == "local-notes.pdf"
            await send(ws, "text_input", {"text": "知识库：Mochi memory"}, str(uuid4()))
            assert "local-notes.pdf" in (await until(ws, "behavior_plan"))["payload"]["text"]
            await until(ws, "device_snapshot", lambda m: m["payload"]["active_turn"] is None)
            assert (await request(ws, {"op": "history_list"}))["items"][0]["turn_count"] == 2
            due = (datetime.now(UTC) + timedelta(minutes=2)).isoformat()
            reminder = await request(
                ws, {"op": "reminder_add", "title": "smoke fixture", "due_at": due}
            )
            await request(ws, {"op": "reminder_confirm", "id": reminder["id"]})
            await request(
                ws,
                {
                    "op": "mcp_request",
                    "request": {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "initialize",
                        "params": {"protocolVersion": "2025-03-26"},
                    },
                },
            )
            tool = await request(
                ws,
                {
                    "op": "mcp_request",
                    "request": {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {"name": "current_time"},
                    },
                },
            )
            assert "北京时间" in tool["result"]["content"][0]["text"]
        for _ in range(20):
            response = await client.post("/api/device-session", json={"device_id": owner})
            if response.status_code == 200:
                break
            assert response.status_code == 409
            await asyncio.sleep(0.02)
        ticket = response.json()
        async with connect(url, origin=base) as ws:
            await ws.send(json.dumps({"type": "hello", **ticket}))
            await until(ws, "hello")
            await until(ws, "device_snapshot")
            assert (await request(ws, {"op": "memory_list"}))["items"][0]["status"] == "confirmed"
            assert (await request(ws, {"op": "document_list"}))["items"][0]["version"] == 1
            assert (await request(ws, {"op": "reminder_list"}))["items"][0]["status"] == "active"
            await request(ws, {"op": "document_delete", "id": created["id"], "version": 1})
            assert not (await request(ws, {"op": "knowledge_query", "query": "Mochi"}))["sources"]
            await request(ws, {"op": "memory_delete", "id": item["id"], "revision": 2})
            assert not (await request(ws, {"op": "memory_search", "query": "薄荷绿"}))["items"]
        return {
            "health": health,
            "websocket": "passed",
            "received_frames": frames,
            "checks": [
                "completed_chat_candidate",
                "explicit_memory_confirmation",
                "local_vector_memory_search",
                "authenticated_pdf_upload",
                "bm25_faiss_rrf",
                "versioned_citations",
                "knowledge_chat_route",
                "extractive_session_history",
                "confirmed_durable_reminder",
                "readonly_mcp_tool",
                "reconnect_restore",
                "delete_removes_retrieval",
            ],
            "note": "Synthetic data, hash vectors and extracts; no paid API or semantic benchmark",
        }


if __name__ == "__main__":
    main(verify, "phase5")
