import asyncio
import json
import logging
from uuid import uuid4

import httpx
import pytest

from app.config import Settings
from app.events import EventBus
from app.foundation import run_smoke
from app.gateway.messages import DownExpression
from app.gateway.virtual import VirtualDevice
from app.main import create_app
from app.observability import JsonFormatter, trace_id, trace_scope


async def test_virtual_device_mock_loop_and_touch_bypass():
    report = await run_smoke(Settings())
    assert report["simulated"] is True
    assert report["provider_calls"] == 1
    assert report["touch_provider_calls"] == report["handler_failures"] == 0
    assert [m["type"] for m in report["responses"]] == ["behavior_plan", "expression"]
    assert all(m["simulated"] and m["turn_id"] for m in report["responses"])


async def test_virtual_adapter_rejects_other_session():
    device = VirtualDevice(EventBus())
    command = DownExpression(
        type="expression",
        device_id=device.device_id,
        session_id=uuid4(),
        turn_id=uuid4(),
        simulated=True,
        payload={"name": "smile"},
    )
    with pytest.raises(ValueError, match="mismatch"):
        await device.receive(command)


async def test_fastapi_lifespan_health_and_shutdown(tmp_path):
    app = create_app(Settings(data_dir=tmp_path))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get("/health")
            assert response.status_code == 200
            assert response.json()["simulated"] is True
            assert response.json()["status"] == "ok"
        assert app.state.bus.started
    assert not app.state.bus.started


async def test_contextvars_keep_concurrent_traces_separate():
    async def scoped(value):
        with trace_scope(value):
            await asyncio.sleep(0)
            return trace_id.get()

    assert await asyncio.gather(scoped("a"), scoped("b")) == ["a", "b"]
    assert trace_id.get() is None


def test_structured_logs_use_trace_and_do_not_dump_record_extras():
    record = logging.LogRecord("mochi.test", logging.INFO, "", 0, "event_received", (), None)
    record.api_key = "secret-fixture"
    with trace_scope("trace-fixture"):
        line = JsonFormatter().format(record)
    assert "secret-fixture" not in line
    assert json.loads(line)["trace_id"] == "trace-fixture"
