"""Telemetry/session binding and explicit cancellation barrier for native Body transport."""

import asyncio
import time

from app.gateway.body_models import BodyContext


class BodyCoordinator:
    async def handle_body_event(self, session, event):
        if event.type in {"body_status", "cancel_ack"} and session.profile.kind != "body":
            session.error("unsupported_event", "该事件需要经过原生 Body 鉴权入口。", event)
            return True
        if session.profile.kind != "body":
            return False
        if event.type == "cancel_ack":
            pending = session.pending_cancels.get(event.payload.cancel_id)
            if pending is None:
                if event.payload.cancel_id not in session.acknowledged_cancels:
                    session.error("unknown_cancel", "取消回执不属于当前待确认指令。", event)
                return True
            turn, scope, command = pending
            if (event.turn_id, event.payload.scope, event.payload.command_id) != (
                turn,
                scope,
                command,
            ):
                session.error("invalid_cancel_ack", "取消回执的轮次或范围不匹配。", event)
                return True
            session.pending_cancels.pop(event.payload.cancel_id)
            session.acknowledged_cancels.append(event.payload.cancel_id)
            if not session.pending_cancels and session.cancel_timer:
                session.cancel_timer.cancel()
                session.cancel_timer = None
            session.status()
            return True
        if event.type == "body_status":
            status = event.payload
            context = BodyContext(
                boot_nonce=status.boot_nonce,
                session_nonce=status.session_nonce,
                session_epoch=status.session_epoch,
            )
            if (
                context != session.profile.body_context
                or status.uptime_ms < session.body_uptime_ms
                or status.simulated != session.profile.simulated
            ):
                await self.cancel(session, "safety")
                session.error(
                    "body_session_changed", "Body 上下文或运行模式变化，必须重新鉴权连接。", event
                )
                session.close_code = 1008
                session.closed.set()
                return True
            session.body_status = status
            session.body_received_at = time.monotonic()
            session.body_uptime_ms = status.uptime_ms
            session.battery_percent = status.battery.soc_percent
            session.charging = {"not_charging": False, "done": False, "charging": True}.get(
                status.battery.charging_state
            )
            session.safety_stop = (
                status.safety_latched
                or status.device_state == "fault"
                or any(e.latched for e in status.safety_events)
            )
            # Do not collapse battery/core temperature into the simulator's 45 C threshold.
            session.temperature_c = None
            if session.safety_stop:
                await self.cancel(session, "safety")
            self.process_motion(session)
            session.status()
            return True
        if event.type == "companion_tick":
            self.process_motion(session)  # A stale or lost sensor report revokes active requests.
        if session.pending_cancels and event.type in {
            "text_input",
            "voice_input",
            "touch",
            "wakeup",
        }:
            session.error(
                "cancellation_pending", "请先停止旧动作和音频并确认取消，再发起新轮次。", event
            )
            return True
        return False


async def cancellation_deadline(session):
    try:
        await asyncio.sleep(session.profile.cancel_timeout_s)
        if session.pending_cancels:
            session.close_code = 1011
            session.closed.set()
    except asyncio.CancelledError:
        raise
