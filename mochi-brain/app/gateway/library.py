import asyncio
import secrets
import time
from urllib.parse import unquote
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request

from app.events import BackpressureError
from app.gateway.frames import DocumentImportEvent
from app.gateway.websocket import local_origin_allowed, loopback_peer
from app.rag.documents import MAX_BYTES, filename
from app.rag.engine import validate_category

router = APIRouter()


@router.post("/api/library/import")
async def import_document(request: Request):
    if not loopback_peer(request.client) or not local_origin_allowed(request.headers):
        raise HTTPException(403, "Local same-origin requests only")
    hub = request.app.state.hub
    try:
        session = hub.sessions[UUID(request.headers.get("x-session-id", ""))]
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        if (
            session.profile.kind != "simulator"
            or not token
            or not secrets.compare_digest(token, session.library_token)
            or session.closed.is_set()
        ):
            raise ValueError
    except (ValueError, KeyError):
        raise HTTPException(401, "Active device capability required") from None
    if session.uploading or (session.library_task and not session.library_task.done()):
        raise HTTPException(409, "A library operation is already running")
    session.uploading = True
    try:
        name = filename(unquote(request.headers.get("x-document-name", "")))
        expected = request.headers.get("x-document-version")
        if expected and (not expected.isdecimal() or not 0 < int(expected) < 1000000):
            raise ValueError("Invalid document version")
        allow = request.headers.get("x-allow-external", "false") == "true"
        category = validate_category(request.headers.get("x-document-category", "general"))
        content = bytearray()
        async with asyncio.timeout(15):
            async for part in request.stream():
                content.extend(part)
                if len(content) > MAX_BYTES:
                    raise HTTPException(413, "Document exceeds 5 MiB")
        if not content:
            raise ValueError("Empty document")
        identity = uuid4()
        await request.app.state.bus.publish(
            DocumentImportEvent(
                device_id=session.device_id,
                session_id=session.session_id,
                turn_id=uuid4(),
                message_id=identity,
                payload={
                    "name": name,
                    "data": bytes(content),
                    "allow_external": allow,
                    "expected_version": int(expected) if expected else None,
                    "category": category,
                },
            )
        )
        return {"request_id": str(identity), "status": "queued"}
    except BackpressureError:
        raise HTTPException(503, "Library queue is busy") from None
    except TimeoutError:
        raise HTTPException(408, "Upload timed out") from None
    except ValueError:
        raise HTTPException(422, "Invalid filename, format or document metadata") from None
    finally:
        session.uploading = False


class LibraryCoordinator:
    async def handle_library_event(self, session, event):
        if event.type == "companion_tick":
            prefs = session.companion.preferences
            from app.gateway.companion import behavior_context

            hour = behavior_context(session).hour
            quiet = prefs.do_not_disturb or (prefs.night_rest and (hour >= 22 or hour < 8))
            if not quiet and session.connected and not session.safety_stop:
                for reminder in session.library.reminders.due():
                    if time.monotonic() - session.reminder_sent.get(reminder["id"], -100) >= 30:
                        session.reminder_sent[reminder["id"]] = time.monotonic()
                        session.emit(
                            "reminder_due",
                            {key: reminder[key] for key in ("id", "title", "due_at")},
                        )
            return False
        if event.type not in {"library_request", "document_file"}:
            return False
        if session.library_task and not session.library_task.done():
            op = getattr(event.payload, "op", "")
            if op in {"memory_delete", "history_delete", "document_delete", "document_permission"}:
                session.library_task.cancel()
                await asyncio.gather(session.library_task, return_exceptions=True)
            else:
                session.error("library_busy", "上一项记忆或知识操作仍在进行，请稍后重试。", event)
                return True
        session.library_task = asyncio.create_task(self._library_job(session, event))
        return True

    async def _library_job(self, session, event):
        op = event.payload.op if event.type == "library_request" else "document_import"
        try:
            async with asyncio.timeout(20):
                invalidates_context = op in {
                    "memory_delete",
                    "memory_edit",
                    "memory_decide",
                    "history_delete",
                    "document_delete",
                    "document_import",
                    "document_permission",
                }
                if invalidates_context and session.active_turn:
                    await self.cancel(session, "user")
                if event.type == "document_file":
                    p = event.payload
                    result = await session.library.knowledge.ingest(
                        p.name, p.data, p.allow_external, p.expected_version, p.category
                    )
                else:
                    result = await session.library.request(event.payload)
                if session.closed.is_set():
                    return
                if invalidates_context:
                    # Deleted facts cannot survive in working context.
                    session.agent.history.clear()
                session.emit(
                    "library_result", {"request_id": event.message_id, "op": op, "data": result}
                )
                session.trace("library_completed", event)
        except asyncio.CancelledError:
            if not session.closed.is_set():
                session.error("library_cancelled", "该操作已取消，请以最新列表为准。", event)
            raise
        except Exception:
            session.error(
                "library_failed", "操作未完成：请检查内容、版本、确认状态及外发配置后重试。", event
            )
            session.trace("library_failed", event)
