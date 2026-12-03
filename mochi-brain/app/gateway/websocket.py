"""Local-only ticket handshake, wire validation and a single bounded WS writer."""

import asyncio
import ipaddress
import json
import secrets
import sqlite3
from collections import deque
from datetime import UTC, datetime
from time import monotonic
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import Field, ValidationError

from app.events import BackpressureError
from app.gateway.adapters import BodyAdapter, SimulatorAdapter
from app.gateway.body_models import BodyHello
from app.gateway.device_policy import DeviceProfile, UnsupportedCapability
from app.gateway.messages import PROTOCOL_VERSION, StrictModel, uplink_adapter

MAX_MESSAGE_BYTES = 65536


class SessionRequest(StrictModel):
    device_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_.:-]+$")


class ClientHello(SessionRequest):
    type: str = Field(pattern="^hello$")
    protocol_version: str = Field(pattern="^0\\.1-draft$")
    session_id: UUID
    token: str = Field(min_length=20, max_length=128)
    audio_envelope: Literal["mochi-pcm-v1"] | None = None


class TicketStore:
    def __init__(self):
        self.pending: dict[str, tuple[str, UUID, float]] = {}

    def issue(self, device_id: str) -> dict:
        now = monotonic()
        self.pending = {k: v for k, v in self.pending.items() if v[2] > now}
        if len(self.pending) >= 64:
            raise HTTPException(429, "Too many pending sessions")
        token, session_id = secrets.token_urlsafe(24), uuid4()
        self.pending[token] = (device_id, session_id, now + 30)
        return {
            "device_id": device_id,
            "session_id": str(session_id),
            "token": token,
            "protocol_version": PROTOCOL_VERSION,
        }

    def consume(self, hello: ClientHello) -> bool:
        ticket = self.pending.pop(hello.token, None)
        return bool(
            ticket
            and ticket[0] == hello.device_id
            and ticket[1] == hello.session_id
            and ticket[2] > monotonic()
        )


def loopback_peer(client) -> bool:
    try:
        return bool(client and ipaddress.ip_address(client.host).is_loopback)
    except ValueError:
        return False


def local_origin_allowed(headers) -> bool:
    host = headers.get("host", "")
    try:
        if urlsplit(f"http://{host}").hostname not in {"localhost", "127.0.0.1", "::1"}:
            return False
        origin = headers.get("origin")
        if not origin:  # Local native clients can obtain the same one-use ticket.
            return True
        parsed = urlsplit(origin)
        return parsed.scheme in {"http", "https"} and parsed.netloc == host
    except ValueError:
        return False


router = APIRouter()


@router.post("/api/device-session")
async def create_device_session(request: Request, data: SessionRequest):
    if not loopback_peer(request.client) or not local_origin_allowed(request.headers):
        raise HTTPException(403, "Local same-origin requests only")
    if data.device_id.startswith("body:"):
        raise HTTPException(403, "Body identities require native device credentials")
    if len(request.app.state.hub.sessions) >= 8:
        raise HTTPException(429, "Too many connected devices")
    if any(s.device_id == data.device_id for s in request.app.state.hub.sessions.values()):
        raise HTTPException(409, "Device already connected")
    return request.app.state.tickets.issue(data.device_id)


async def receive_text(ws: WebSocket, deadline_s: float) -> str:
    frame = await asyncio.wait_for(ws.receive(), deadline_s)
    if frame["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(frame.get("code", 1000))
    raw = frame.get("text")
    if raw is None:
        raise ValueError("Binary input not enabled in Phase 2")
    if len(raw.encode("utf-8")) > MAX_MESSAGE_BYTES:
        raise ValueError("Message too large")
    return raw


@router.websocket("/ws/device")
async def device_socket(ws: WebSocket):
    if not loopback_peer(ws.client) or not local_origin_allowed(ws.headers):
        await ws.close(code=1008)
        return
    await ws.accept()
    try:
        hello = ClientHello.model_validate_json(await receive_text(ws, 5))
        if (
            hello.device_id.startswith("body:")
            or not ws.app.state.tickets.consume(hello)
            or len(ws.app.state.hub.sessions) >= 8
            or any(s.device_id == hello.device_id for s in ws.app.state.hub.sessions.values())
        ):
            await ws.close(code=1008)
            return
    except (ValidationError, ValueError, TimeoutError):
        await ws.close(code=1008)
        return
    except WebSocketDisconnect:
        return

    await serve_device(
        ws, hello.device_id, hello.session_id, hello.audio_envelope, SimulatorAdapter()
    )


@router.websocket("/ws/body")
async def body_socket(ws: WebSocket):
    settings = ws.app.state.hub.settings.body
    if (
        not settings.enabled
        or ws.headers.get("origin") is not None
        or ws.scope.get("query_string")
        or (ws.scope.get("scheme") != "wss" and not loopback_peer(ws.client))
        or not ws.app.state.body_credentials.accepts(
            ws.headers.get("device-id", ""), ws.headers.get("authorization", "")
        )
    ):
        await ws.close(code=1008)
        return
    try:
        UUID(ws.headers.get("client-id", ""))
    except ValueError:
        await ws.close(code=1008)
        return
    await ws.accept()
    try:
        hello = BodyHello.model_validate_json(await receive_text(ws, 5))
        hub = ws.app.state.hub
        if (
            hello.device_id != ws.headers.get("device-id")
            or len(hub.sessions) >= 8
            or any(s.device_id == hello.device_id for s in hub.sessions.values())
        ):
            raise ValueError("Unavailable identity")
        profile = DeviceProfile(
            kind="body",
            transport_profile=hello.transport_profile,
            capabilities=hello.capabilities,
            body_context=hello.body_context,
            allow_motion_requests=settings.allow_motion_requests,
            simulated=settings.simulated,
            telemetry_timeout_s=settings.telemetry_timeout_s,
            cancel_timeout_s=settings.cancel_timeout_s,
        )
    except (ValidationError, ValueError, TimeoutError):
        await ws.close(code=1008)
        return
    except WebSocketDisconnect:
        return
    await serve_device(
        ws, hello.device_id, uuid4(), hello.capabilities.audio_envelope, BodyAdapter(profile)
    )


async def serve_device(ws, device_id, session_id, audio_envelope, adapter):
    hub, bus = ws.app.state.hub, ws.app.state.bus
    try:
        session = hub.attach(
            device_id, session_id, audio_envelope is not None, profile=adapter.profile
        )
    except (ValueError, sqlite3.DatabaseError):
        await ws.close(code=1011, reason="Companion profile unavailable; saved data preserved")
        return
    tasks = []

    async def writer():
        while True:
            message = await session.outgoing.get()
            if not isinstance(message, bytes):
                message = adapter.encode(message)
                if message is None:
                    continue
            send = ws.send_bytes(message) if isinstance(message, bytes) else ws.send_json(message)
            await asyncio.wait_for(send, 3)

    async def reader():
        arrivals = deque()
        controls = deque()
        while True:
            frame = await asyncio.wait_for(ws.receive(), 65)
            if frame["type"] == "websocket.disconnect":
                raise WebSocketDisconnect(frame.get("code", 1000))
            now = monotonic()
            while arrivals and arrivals[0] < now - 1:
                arrivals.popleft()
            arrivals.append(now)
            if len(arrivals) > (400 if session.profile.kind == "body" else 30):
                raise ValueError("Rate limit exceeded")
            binary = frame.get("bytes")
            if binary is not None:
                if not session.audio_enabled:
                    raise ValueError("Audio envelope not negotiated")
                try:
                    event = adapter.decode_audio(binary, session)
                    await bus.publish(event)
                except (ValueError, BackpressureError):
                    session.error("invalid_audio", "音频帧格式或队列状态不合法。")
                continue
            raw = frame.get("text", "")
            if len(raw.encode("utf-8")) > adapter.profile.capabilities.max_json_bytes:
                raise ValueError("Message too large")
            try:
                wire = json.loads(raw)
                if session.profile.kind == "body" and not (
                    isinstance(wire, dict) and wire.get("type") == "audio_ack"
                ):
                    while controls and controls[0] < now - 1:
                        controls.popleft()
                    controls.append(now)
                    if len(controls) > 30:
                        session.closed.set()
                        return
                required = {
                    "protocol_version",
                    "device_id",
                    "session_id",
                    "turn_id",
                    "message_id",
                    "timestamp",
                    "type",
                    "payload",
                }
                if not isinstance(wire, dict) or not required.issubset(wire):
                    raise ValueError("Missing envelope fields")
                event = uplink_adapter.validate_json(raw)
                if event.device_id != session.device_id or event.session_id != session.session_id:
                    session.error("identity_mismatch", "消息不属于当前设备会话。")
                    continue
                age = abs((datetime.now(UTC) - event.timestamp).total_seconds())
                if age > 120:
                    session.error("expired_event", "消息时间已过期，请重试。", event)
                    continue
            except (ValueError, ValidationError):
                session.error("invalid_message", "消息格式或字段不合法。")
                continue
            try:
                adapter.admit(event)
            except UnsupportedCapability:
                session.error(
                    "unsupported_event", "当前设备未协商该能力，或此入口不允许该操作。", event
                )
                continue
            if event.message_id in session.seen_messages:
                session.emit(
                    "event_receipt",
                    {"event_id": event.message_id, "status": "duplicate"},
                    event.turn_id,
                )
                continue
            try:
                await bus.publish(event)
            except BackpressureError:
                session.error("busy", "事件队列繁忙，本次消息未入队。", event)
                continue
            session.seen_messages[event.message_id] = True
            if len(session.seen_messages) > 256:
                session.seen_messages.popitem(last=False)
            if event.type not in {"ping", "audio_ack"}:
                session.emit(
                    "event_receipt",
                    {"event_id": event.message_id, "status": "queued"},
                    event.turn_id,
                )
                session.trace("received", event)

    try:
        await ws.send_json(
            {
                "type": "hello",
                "protocol_version": PROTOCOL_VERSION,
                "device_id": session.device_id,
                "session_id": str(session.session_id),
                "simulated": session.profile.simulated,
                "heartbeat_s": 20,
                "audio_envelope": audio_envelope,
                "provider_mode": hub.settings.provider.mode,
                **(
                    {
                        "library_token": session.library_token,
                        "provider_services": session.providers.service_modes,
                    }
                    if session.profile.kind == "simulator"
                    else {
                        "transport_profile": session.profile.transport_profile,
                        "capabilities": session.profile.capabilities.model_dump(mode="json"),
                        "body_context": session.profile.body_context.model_dump(mode="json"),
                        "server_time": datetime.now(UTC).isoformat(),
                        "hardware_verified": False,
                    }
                ),
            }
        )
        session.status()
        tasks = [
            asyncio.create_task(writer()),
            asyncio.create_task(reader()),
            asyncio.create_task(session.closed.wait()),
        ]
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await hub.detach(session)
        try:
            await ws.close(code=session.close_code)
        except (RuntimeError, WebSocketDisconnect):
            pass
