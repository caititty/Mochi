"""Content-free JSON logs and trace propagation; no prompts, audio or credentials."""

import json
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from uuid import uuid4

trace_id: ContextVar[str | None] = ContextVar("trace_id", default=None)


@contextmanager
def trace_scope(value: str | None = None):
    token = trace_id.set(value or uuid4().hex)
    try:
        yield trace_id.get()
    finally:
        trace_id.reset(token)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                # Callers pass fixed event names, never user/provider content.
                "event": record.getMessage(),
                "trace_id": trace_id.get(),
            },
            ensure_ascii=False,
        )


def configure_logging(level: str) -> None:
    logger = logging.getLogger("mochi")
    logger.setLevel(level)
    logger.propagate = False
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
