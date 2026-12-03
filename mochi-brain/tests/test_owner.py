"""Owner-to-device isolation, online revocation and local management lifecycle."""

import asyncio
import json
from argparse import Namespace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from test_body import IDENTITY, KEY, native

from app.config import BodySettings, OwnerSettings, ProviderSettings, Settings, load_settings
from app.main import create_app
from app.owner.client import run_owner

OTHER = "body:another-device"
OWNER_KEY = "owner-fixture-independent-key-123456789"
OTHER_KEY = "other-owner-fixture-key-123456789012345"


@pytest.fixture
async def owner_app(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCHI_BODY_KEYS", json.dumps({IDENTITY: KEY}))
    monkeypatch.setenv("MOCHI_OWNER_KEYS", json.dumps({IDENTITY: OWNER_KEY, OTHER: OTHER_KEY}))
    app = create_app(
        Settings(
            data_dir=tmp_path,
            provider=ProviderSettings(mock_delay_s=0.01),
            body=BodySettings(enabled=True),
            owner=OwnerSettings(enabled=True),
        )
    )
    async with app.router.lifespan_context(app):
        yield app


async def request(
    app, data, identity=IDENTITY, key=OWNER_KEY, *, peer="127.0.0.1", headers=None, query=""
):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=(peer, 12345)),
        base_url="http://127.0.0.1:8000",
    ) as client:
        return await client.post(
            f"/api/owner/{identity}/library" + query,
            json=data,
            headers={"Authorization": "Bearer " + key, **(headers or {})},
        )


async def operation(app, data, identity=IDENTITY, key=OWNER_KEY):
    result = await request(app, data, identity, key)
    assert result.status_code == 200, result.text
    assert result.json()["device_id"] == identity
    return result.json()["data"]


def test_explicit_owner_configuration():
    assert not Settings().owner.enabled
    assert load_settings(environ={"MOCHI_OWNER_ENABLED": "true"}).owner.enabled


@pytest.mark.parametrize("keys", [None, {}, {IDENTITY: "short"}])
async def test_owner_startup_requires_valid_credentials(tmp_path, monkeypatch, keys):
    monkeypatch.setenv("MOCHI_OWNER_KEYS", json.dumps(keys))
    app = create_app(Settings(data_dir=tmp_path, owner=OwnerSettings(enabled=True)))
    with pytest.raises(ValueError) as error:
        async with app.router.lifespan_context(app):
            pass
    assert "short" not in str(error.value)


async def test_owner_device_key_reuse_is_rejected_across_identities(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCHI_BODY_KEYS", json.dumps({IDENTITY: KEY}))
    monkeypatch.setenv("MOCHI_OWNER_KEYS", json.dumps({OTHER: KEY}))
    app = create_app(
        Settings(
            data_dir=tmp_path, owner=OwnerSettings(enabled=True), body=BodySettings(enabled=True)
        )
    )
    with pytest.raises(ValueError, match="must differ"):
        async with app.router.lifespan_context(app):
            pass


async def test_owner_disabled_by_default(tmp_path):
    app = create_app(Settings(data_dir=tmp_path))
    async with app.router.lifespan_context(app):
        assert (await request(app, {"op": "memory_list"})).status_code == 404


@pytest.mark.parametrize(
    "key,identity",
    [(KEY, IDENTITY), ("wrong", IDENTITY), (OWNER_KEY, OTHER), (OWNER_KEY, "virtual-mochi")],
)
async def test_owner_credential_is_bound_and_device_key_has_no_management_access(
    owner_app, key, identity
):
    response = await request(owner_app, {"op": "memory_list"}, identity, key)
    assert response.status_code == 401 and key not in response.text


@pytest.mark.parametrize(
    "options",
    [
        {"peer": "192.0.2.1"},
        {"query": "?token=unused"},
        {"headers": {"Origin": "https://evil.invalid"}},
        {"headers": {"Host": "evil.invalid"}},
    ],
)
async def test_owner_local_boundary(owner_app, options):
    assert (await request(owner_app, {"op": "memory_list"}, **options)).status_code == 403


async def test_offline_owner_memory_confirmation_and_cross_device_records(owner_app):
    item = await operation(owner_app, {"op": "memory_add", "key": "饮料", "content": "我喜欢抹茶"})
    records = (await operation(owner_app, {"op": "memory_list"}))["items"]
    assert records[0]["id"] == item["id"] and records[0]["status"] == "candidate"
    await operation(
        owner_app, {"op": "memory_decide", "id": item["id"], "revision": 1, "confirm": True}
    )
    assert (await operation(owner_app, {"op": "memory_search", "query": "抹茶"}))["items"]
    assert not (await operation(owner_app, {"op": "memory_list"}, OTHER, OTHER_KEY))["items"]
    denied = await request(
        owner_app, {"op": "memory_delete", "id": item["id"], "revision": 2}, OTHER, OTHER_KEY
    )
    assert denied.status_code == 409
    await operation(
        owner_app, {"op": "memory_edit", "id": item["id"], "revision": 2, "content": "我喜欢红茶"}
    )
    updated = (await operation(owner_app, {"op": "memory_list"}))["items"][0]
    assert updated["content"] == "我喜欢红茶" and updated["status"] == "candidate"
    stale = await request(owner_app, {"op": "memory_delete", "id": item["id"], "revision": 2})
    assert stale.status_code == 409
    await operation(
        owner_app, {"op": "memory_delete", "id": item["id"], "revision": updated["revision"]}
    )
    assert not (await operation(owner_app, {"op": "memory_list"}))["items"]
    assert not owner_app.state.hub.sessions


async def test_owner_knowledge_import_versions_and_revocation(owner_app):
    doc = await operation(
        owner_app, {"op": "document_import", "name": "笔记.md", "text": "麻薯的充电接口是 USB-C。"}
    )
    answer = await operation(owner_app, {"op": "knowledge_query", "query": "麻薯的充电接口"})
    assert "USB-C" in answer["text"] and answer["sources"]
    await operation(
        owner_app,
        {
            "op": "document_import",
            "name": "笔记.md",
            "expected_version": 1,
            "text": "麻薯的充电接口是待确认设计。",
        },
    )
    old = await request(owner_app, {"op": "document_delete", "id": doc["id"], "version": 1})
    assert old.status_code == 409
    await operation(
        owner_app,
        {"op": "document_permission", "id": doc["id"], "version": 2, "allow_external": False},
    )
    await operation(owner_app, {"op": "document_delete", "id": doc["id"], "version": 2})
    assert not (await operation(owner_app, {"op": "document_list"}))["items"]


async def test_owner_reminders_still_require_confirmation(owner_app):
    reminder = await operation(
        owner_app,
        {
            "op": "reminder_add",
            "title": "休息一下",
            "due_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        },
    )
    listed = (await operation(owner_app, {"op": "reminder_list"}))["items"]
    assert listed[0]["status"] == "pending"
    await operation(owner_app, {"op": "reminder_confirm", "id": reminder["id"]})
    assert (await operation(owner_app, {"op": "reminder_list"}))["items"][0]["status"] == "active"
    await operation(owner_app, {"op": "reminder_cancel", "id": reminder["id"]})
    assert (await operation(owner_app, {"op": "reminder_list"}))["items"][0][
        "status"
    ] == "cancelled"


@pytest.mark.parametrize(
    "name,content", [("中文笔记.txt", "麻薯喜欢安静地陪伴。".encode()), ("无效.exe", b"bad")]
)
async def test_owner_binary_upload_is_scoped(owner_app, name, content):
    from urllib.parse import quote

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=owner_app), base_url="http://127.0.0.1:8000"
    ) as client:
        response = await client.post(
            f"/api/owner/{IDENTITY}/import",
            headers={"Authorization": "Bearer " + OWNER_KEY, "X-Document-Name": quote(name)},
            content=content,
        )
        assert response.status_code == (200 if name.endswith(".txt") else 422)
        denied = await client.post(
            f"/api/owner/{IDENTITY}/import",
            headers={"Authorization": "Bearer " + KEY, "X-Document-Name": quote(name)},
            content=content,
        )
        assert denied.status_code == 401
    assert not (await operation(owner_app, {"op": "document_list"}, OTHER, OTHER_KEY))["items"]


async def test_invalid_json_and_oversize_do_not_echo_private_inputs(owner_app):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=owner_app), base_url="http://127.0.0.1:8000"
    ) as client:
        headers = {"Authorization": "Bearer " + OWNER_KEY}
        for raw, code in [
            (b'{"op":"unknown","private":"secret-fixture"}', 422),
            (b"x" * 65537, 413),
        ]:
            response = await client.post(
                f"/api/owner/{IDENTITY}/library", headers=headers, content=raw
            )
            assert response.status_code == code and "secret-fixture" not in response.text
    assert not owner_app.state.owner.busy


async def test_owner_deletion_cancels_online_turn_and_clears_working_history(owner_app):
    async with native(owner_app) as socket:
        turn = str(uuid4())
        await socket.send(socket.event("text_input", {"text": "你好"}, turn))
        await socket.until("behavior_plan")
        session = next(iter(owner_app.state.hub.sessions.values()))
        assert session.agent.history
        history = (await operation(owner_app, {"op": "history_list"}))["items"]

        class HangingLLM:
            async def stream(self, request):
                await asyncio.sleep(60)
                yield

        session.providers.llm = HangingLLM()
        next_turn = str(uuid4())
        await socket.send(socket.event("text_input", {"text": "陪我说说话"}, next_turn))
        await socket.until("device_snapshot", lambda m: m["payload"]["active_turn"] == next_turn)
        await operation(owner_app, {"op": "history_delete", "id": history[0]["id"]})
        cancel = await socket.until("cancel")
        assert cancel["turn_id"] == next_turn and session.pending_cancels
        assert not session.agent.history and session.active_turn is None
        assert not (await operation(owner_app, {"op": "history_list"}))["items"]


async def test_slow_owner_job_blocks_same_device_and_new_body_turn_only(owner_app, monkeypatch):
    from app.library.runtime import LibraryRuntime

    original = LibraryRuntime.request
    entered, release = asyncio.Event(), asyncio.Event()

    async def delayed(runtime, data):
        if runtime.memory.owner == IDENTITY:
            entered.set()
            await release.wait()
        return await original(runtime, data)

    monkeypatch.setattr(LibraryRuntime, "request", delayed)
    async with native(owner_app) as socket:
        task = asyncio.create_task(request(owner_app, {"op": "memory_list"}))
        try:
            await entered.wait()
            assert (await request(owner_app, {"op": "memory_list"})).status_code == 409
            assert (
                await request(owner_app, {"op": "memory_list"}, OTHER, OTHER_KEY)
            ).status_code == 200
            await socket.send(socket.event("text_input", {"text": "你好"}, str(uuid4())))
            await socket.until("error", lambda m: m["payload"]["code"] == "library_maintenance")
            await socket.send(socket.event("ping", {}))
            await socket.until("pong")
        finally:
            release.set()
            await task
        assert not owner_app.state.owner.busy
        await socket.send(socket.event("text_input", {"text": "你好"}, str(uuid4())))
        await socket.until("behavior_plan")


async def test_owner_task_cancel_releases_busy_without_detaching_body(owner_app, monkeypatch):
    from app.library.runtime import LibraryRuntime

    entered = asyncio.Event()

    async def hanging(runtime, data):
        entered.set()
        await asyncio.sleep(60)

    monkeypatch.setattr(LibraryRuntime, "request", hanging)
    task = asyncio.create_task(request(owner_app, {"op": "memory_list"}))
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert not owner_app.state.owner.busy and not owner_app.state.owner.tasks


async def test_owner_cli_uses_loopback_and_keeps_key_out_of_payload(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCHI_OWNER_KEYS", json.dumps({IDENTITY: OWNER_KEY}))
    path = tmp_path / "request.json"
    path.write_text('{"op":"memory_list"}')
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(200, json={"device_id": IDENTITY, "data": {"items": []}})

    real_client = httpx.AsyncClient

    def client(**options):
        assert options["trust_env"] is False and options["follow_redirects"] is False
        return real_client(transport=httpx.MockTransport(handler), **options)

    monkeypatch.setattr("app.owner.client.httpx.AsyncClient", client)
    result = await run_owner(
        Namespace(device_id=IDENTITY, port=8000, request=path, file=None, expected_version=None)
    )
    assert result["data"]["items"] == [] and seen[0].url.host == "127.0.0.1"
    assert seen[0].headers["authorization"] == "Bearer " + OWNER_KEY
    assert OWNER_KEY.encode() not in seen[0].content and OWNER_KEY not in str(seen[0].url)


@pytest.mark.parametrize("kind", ["pdf", "docx"])
async def test_owner_pdf_docx_upload_uses_existing_isolated_parser(owner_app, kind):
    from test_rag import docx_bytes, pdf_bytes

    raw = pdf_bytes() if kind == "pdf" else docx_bytes()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=owner_app), base_url="http://127.0.0.1:8000"
    ) as client:
        response = await client.post(
            f"/api/owner/{IDENTITY}/import",
            headers={"Authorization": "Bearer " + OWNER_KEY, "X-Document-Name": "notes." + kind},
            content=raw,
        )
        assert response.status_code == 200
        documents = (await operation(owner_app, {"op": "document_list"}))["items"]
        assert len(documents) == 1 and documents[0]["chunk_count"] > 0


async def test_owner_permissions_do_not_bypass_global_external_processing_policy(owner_app):
    await operation(
        owner_app,
        {
            "op": "document_import",
            "name": "private.txt",
            "text": "麻薯的充电接口是 USB-C。",
            "allow_external": True,
        },
    )
    response = await request(
        owner_app, {"op": "knowledge_query", "query": "充电接口", "external": True}
    )
    assert response.status_code == 409
    assert not owner_app.state.owner.busy


async def test_owner_can_manage_with_body_transport_disabled(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCHI_OWNER_KEYS", json.dumps({IDENTITY: OWNER_KEY}))
    app = create_app(Settings(data_dir=tmp_path, owner=OwnerSettings(enabled=True)))
    async with app.router.lifespan_context(app):
        assert (await request(app, {"op": "memory_list"})).status_code == 200
        assert not app.state.hub.sessions and not app.state.hub.settings.body.enabled


async def test_owner_deadline_cancels_job_and_releases_device(owner_app, monkeypatch):
    from app.library.runtime import LibraryRuntime

    stopped = asyncio.Event()

    async def hanging(runtime, data):
        try:
            await asyncio.sleep(60)
        finally:
            stopped.set()

    monkeypatch.setattr(LibraryRuntime, "request", hanging)
    monkeypatch.setattr("app.owner.api.OPERATION_TIMEOUT_S", 0.02)
    response = await request(owner_app, {"op": "memory_list"})
    assert response.status_code == 408 and stopped.is_set()
    assert not owner_app.state.owner.busy and not owner_app.state.owner.tasks


async def test_owner_shutdown_cancels_inflight_jobs_before_store_close(owner_app, monkeypatch):
    from app.library.runtime import LibraryRuntime

    entered = asyncio.Event()

    async def hanging(runtime, data):
        entered.set()
        await asyncio.sleep(60)

    monkeypatch.setattr(LibraryRuntime, "request", hanging)
    pending = asyncio.create_task(request(owner_app, {"op": "memory_list"}))
    await entered.wait()
    await owner_app.state.owner.close()
    with pytest.raises(asyncio.CancelledError):
        await pending
    assert not owner_app.state.owner.busy
    assert (await request(owner_app, {"op": "memory_list"})).status_code == 503


async def test_owner_cli_does_not_follow_redirects_or_echo_remote_error(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCHI_OWNER_KEYS", json.dumps({IDENTITY: OWNER_KEY}))
    path = tmp_path / "request.json"
    path.write_text('{"op":"memory_list"}')
    real_client = httpx.AsyncClient

    def client(**options):
        return real_client(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(
                    302, headers={"Location": "https://untrusted.invalid"}, text=OWNER_KEY
                )
            ),
            **options,
        )

    monkeypatch.setattr("app.owner.client.httpx.AsyncClient", client)
    with pytest.raises(ValueError, match="HTTP 302") as error:
        await run_owner(
            Namespace(device_id=IDENTITY, port=8000, request=path, file=None, expected_version=None)
        )
    assert OWNER_KEY not in str(error.value)


@pytest.mark.parametrize(
    "kind,payload",
    [
        ("text_input", {"text": "你好"}),
        (
            "voice_input",
            {"state": "start", "codec": "pcm_s16le", "sample_rate": 16000, "source": "fixture"},
        ),
    ],
)
async def test_owner_job_starting_during_old_turn_cleanup_cannot_be_bypassed(
    owner_app, monkeypatch, kind, payload
):
    from app.library.runtime import LibraryRuntime

    hub = owner_app.state.hub
    original_cancel = hub.cancel
    original_request = LibraryRuntime.request
    clearing, clearance = asyncio.Event(), asyncio.Event()
    editing, finished = asyncio.Event(), asyncio.Event()

    async def slow_cancel(session, reason):
        if reason == "new_turn":
            clearing.set()
            await clearance.wait()
        await original_cancel(session, reason)

    async def slow_request(runtime, data):
        editing.set()
        await finished.wait()
        return await original_request(runtime, data)

    monkeypatch.setattr(hub, "cancel", slow_cancel)
    monkeypatch.setattr(LibraryRuntime, "request", slow_request)
    async with native(owner_app) as socket:
        await socket.send(socket.event(kind, payload, str(uuid4())))
        await clearing.wait()
        task = asyncio.create_task(request(owner_app, {"op": "memory_list"}))
        try:
            await editing.wait()
            clearance.set()
            await socket.until("error", lambda m: m["payload"]["code"] == "library_maintenance")
            session = next(iter(hub.sessions.values()))
            assert session.active_turn is None and session.capture is None
        finally:
            clearance.set()
            finished.set()
            await task
