import asyncio
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import quote
from uuid import UUID, uuid4

import httpx
import pytest
from test_rag import docx_bytes, pdf_bytes
from test_websocket import connected

from app.config import ProviderSettings, Settings
from app.gateway.frames import CompanionTickEvent
from app.main import create_app


@pytest.fixture
async def app(tmp_path):
    instance = create_app(Settings(data_dir=tmp_path, provider=ProviderSettings(mock_delay_s=0.02)))
    async with instance.router.lifespan_context(instance):
        yield instance


async def library(socket, payload):
    event = socket.event("library_request", payload)
    await socket.send(event)
    result = await socket.until(
        "library_result", lambda m: m["payload"]["request_id"] == event["message_id"]
    )
    return result["payload"]["data"]


async def test_memory_chat_confirmation_conflict_edit_delete_and_reconnect(app):
    async with connected(app, "memory-user") as socket:
        turn = str(uuid4())
        await socket.send(socket.event("text_input", {"text": "我喜欢薄荷绿"}, turn))
        await socket.until("behavior_plan")
        await socket.until("device_snapshot", lambda m: m["payload"]["active_turn"] is None)
        state = await library(socket, {"op": "memory_list"})
        candidate = state["items"][0]
        assert candidate["status"] == "candidate" and candidate["source_turn"] == turn
        await library(
            socket, {"op": "memory_decide", "id": candidate["id"], "revision": 1, "confirm": True}
        )
        await socket.send(socket.event("text_input", {"text": "你还记得薄荷绿吗"}, str(uuid4())))
        reply = await socket.until("behavior_plan")
        assert "我喜欢薄荷绿" in reply["payload"]["text"] and reply["payload"]["source"] == "local"
        await socket.until("device_snapshot", lambda m: m["payload"]["active_turn"] is None)
        history = await library(socket, {"op": "history_list"})
        assert history["items"][0]["turn_count"] == 2
    async with connected(app, "memory-user") as socket:
        state = await library(socket, {"op": "memory_list"})
        assert (
            state["items"][0]["id"] == candidate["id"]
            and state["items"][0]["status"] == "confirmed"
        )
        await library(
            socket,
            {"op": "memory_edit", "id": candidate["id"], "revision": 2, "content": "我喜欢天空蓝"},
        )
        state = await library(socket, {"op": "memory_list"})
        assert state["items"][0]["status"] == "candidate"
        await library(socket, {"op": "memory_delete", "id": candidate["id"], "revision": 3})
        assert not (await library(socket, {"op": "memory_search", "query": "薄荷绿"}))["items"]


async def test_knowledge_import_chat_citations_version_replacement_and_delete(app):
    async with connected(app) as socket:
        created = await library(
            socket,
            {
                "op": "document_import",
                "name": "笔记.md",
                "text": "# 麻薯\n\n麻薯使用薄荷绿蝴蝶结，默认本机保存记录。",
            },
        )
        assert created["version"] == 1
        answer = await library(
            socket, {"op": "knowledge_query", "query": "薄荷绿蝴蝶结", "rerank": True}
        )
        assert answer["sources"] and answer["mode"] == "local-extract"
        source = answer["sources"][0]
        read = await library(socket, {"op": "document_read", "citation": source["id"]})
        assert source["text"] == read["text"] and read["name"] == "笔记.md"
        await socket.send(
            socket.event("text_input", {"text": "知识库：薄荷绿蝴蝶结"}, str(uuid4()))
        )
        reply = await socket.until("behavior_plan")
        assert "笔记.md" in reply["payload"]["text"] and "[1]" in reply["payload"]["text"]
        await socket.until("device_snapshot", lambda m: m["payload"]["active_turn"] is None)
        await library(
            socket,
            {
                "op": "document_import",
                "name": "笔记.md",
                "text": "蝴蝶结已经改成紫色。",
                "expected_version": 1,
            },
        )
        await library(socket, {"op": "document_delete", "id": created["id"], "version": 2})
        assert not (await library(socket, {"op": "knowledge_query", "query": "蝴蝶结"}))["sources"]


@pytest.mark.parametrize(
    "name,raw", [("中文文件.pdf", pdf_bytes()), ("中文文件.docx", docx_bytes())]
)
async def test_binary_file_upload_capability_and_event_bus(app, name, raw):
    async with connected(app) as socket:
        hello = next(m for m in socket.history if m["type"] == "hello")
        headers = {
            "X-Session-ID": socket.ticket["session_id"],
            "Authorization": "Bearer " + hello["library_token"],
            "X-Document-Name": quote(name),
        }
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
        ) as client:
            denied = await client.post(
                "/api/library/import", content=raw, headers={"X-Document-Name": quote(name)}
            )
            assert denied.status_code == 401
            other_origin = await client.post(
                "/api/library/import",
                content=raw,
                headers={**headers, "Origin": "https://evil.invalid"},
            )
            assert other_origin.status_code == 403
            response = await client.post("/api/library/import", content=raw, headers=headers)
            assert response.status_code == 200
            result = await socket.until(
                "library_result",
                lambda m: m["payload"]["request_id"] == response.json()["request_id"],
            )
            assert result["payload"]["data"]["chunks"] > 0
            await socket.until("trace", lambda m: m["payload"]["stage"] == "library_completed")
        assert (await library(socket, {"op": "document_list"}))["items"][0]["name"] == name


async def test_cross_device_record_access_invalid_inputs_and_no_internal_file_json(app):
    async with connected(app, "owner") as one, connected(app, "other") as other:
        item = await library(one, {"op": "memory_add", "key": "专业", "content": "计算机"})
        await other.send(
            other.event(
                "library_request",
                {"op": "memory_decide", "id": item["id"], "revision": 1, "confirm": True},
            )
        )
        assert (await other.until("error"))["payload"]["code"] == "library_failed"
        for payload in (
            {"op": "memory_add", "key": "x", "content": "x", "importance": 2},
            {"op": "unknown"},
            {"op": "history_delete", "id": "not-uuid"},
        ):
            await one.send(one.event("library_request", payload))
            assert (await one.until("error"))["payload"]["code"] == "invalid_message"
        await one.send(one.event("document_file", {"name": "a.pdf", "data": "secret"}))
        assert (await one.until("error"))["payload"]["code"] == "invalid_message"
        assert not (await library(other, {"op": "memory_list"}))["items"]


async def test_interrupted_reply_does_not_save_turn_or_candidate(app):
    async with connected(app) as socket:
        turn = str(uuid4())
        await socket.send(socket.event("text_input", {"text": "我喜欢星空"}, turn))
        await socket.until("device_snapshot", lambda m: m["payload"]["active_turn"] == turn)
        await socket.send(socket.event("interrupt", {"reason": "user"}, turn))
        await socket.until("cancel")
        assert not (await library(socket, {"op": "history_list"}))["items"]
        assert not (await library(socket, {"op": "memory_list"}))["items"]


async def test_reminder_two_step_durable_ack_and_dnd_deferral(app):
    async with connected(app, "reminder-user") as socket:
        proposed = await library(
            socket,
            {
                "op": "reminder_add",
                "title": "喝水",
                "due_at": (datetime.now(UTC) + timedelta(minutes=2)).isoformat(),
            },
        )
        row = (await library(socket, {"op": "reminder_list"}))["items"][0]
        assert row["status"] == "pending"
        await library(socket, {"op": "reminder_confirm", "id": proposed["id"]})
    async with connected(app, "reminder-user") as socket:
        assert (await library(socket, {"op": "reminder_list"}))["items"][0]["status"] == "active"
        session = app.state.hub.sessions[UUID(socket.ticket["session_id"])]
        app.state.hub.library_store.db.execute(
            "UPDATE reminders SET due=? WHERE id=?", (time.time() - 1, proposed["id"])
        )
        app.state.hub.library_store.db.commit()
        await socket.send(
            socket.event("companion_settings", {"night_rest": False, "do_not_disturb": True})
        )
        await socket.until(
            "device_snapshot", lambda m: m["payload"]["companion"]["preferences"]["do_not_disturb"]
        )
        await app.state.bus.publish(
            CompanionTickEvent(
                device_id=session.device_id,
                session_id=session.session_id,
                turn_id=uuid4(),
                payload={"seconds": 1},
            )
        )
        await app.state.bus.drain()
        await socket.until("device_snapshot")
        assert not any(m["type"] == "reminder_due" for m in socket.history)
        await socket.send(socket.event("companion_settings", {"do_not_disturb": False}))
        await socket.until(
            "device_snapshot",
            lambda m: not m["payload"]["companion"]["preferences"]["do_not_disturb"],
        )
        await app.state.bus.publish(
            CompanionTickEvent(
                device_id=session.device_id,
                session_id=session.session_id,
                turn_id=uuid4(),
                payload={"seconds": 1},
            )
        )
        due = await socket.until("reminder_due")
        assert due["payload"]["title"] == "喝水" and due["payload"]["id"] == proposed["id"]
        await library(socket, {"op": "reminder_ack", "id": proposed["id"]})
        assert (await library(socket, {"op": "reminder_list"}))["items"][0]["status"] == "delivered"


async def test_mcp_readonly_tools_are_device_scoped_and_mutations_denied(app):
    async with connected(app) as socket:

        async def rpc(method, params=None):
            return await library(
                socket,
                {
                    "op": "mcp_request",
                    "request": {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": method,
                        "params": params or {},
                    },
                },
            )

        assert "error" in await rpc("tools/list")
        initialized = await rpc("initialize", {"protocolVersion": "2025-03-26"})
        assert initialized["result"]["serverInfo"]["name"] == "mochi-local-tools"
        tools = (await rpc("tools/list"))["result"]["tools"]
        assert {"memory_query", "knowledge_query", "current_time"} <= {
            tool["name"] for tool in tools
        }
        assert "set_reminder" not in {tool["name"] for tool in tools}
        denied = await rpc("tools/call", {"name": "set_reminder", "arguments": {"query": "明天"}})
        assert "error" in denied
        result = await rpc("tools/call", {"name": "current_time"})
        assert "北京时间" in result["result"]["content"][0]["text"]


async def test_document_delete_cancels_waiting_query_and_acknowledges_both_requests(app):
    async with connected(app) as socket:
        created = await library(
            socket, {"op": "document_import", "name": "cancel.txt", "text": "Mochi cancel fixture"}
        )
        session = app.state.hub.sessions[UUID(socket.ticket["session_id"])]
        started = asyncio.Event()

        async def blocked(*args):
            started.set()
            await asyncio.Event().wait()

        session.library.knowledge.answer = blocked
        query = socket.event("library_request", {"op": "knowledge_query", "query": "Mochi"})
        await socket.send(query)
        await asyncio.wait_for(started.wait(), 1)
        delete = socket.event(
            "library_request", {"op": "document_delete", "id": created["id"], "version": 1}
        )
        await socket.send(delete)
        error = await socket.until("error")
        assert error["payload"]["event_id"] == query["message_id"]
        assert error["payload"]["code"] == "library_cancelled"
        await socket.until(
            "library_result", lambda m: m["payload"]["request_id"] == delete["message_id"]
        )
        assert not session.library.knowledge.list()
