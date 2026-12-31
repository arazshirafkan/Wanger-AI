"""JSON log lines from an allow-list of fields, so that a careless call cannot write a prompt or a token."""

from __future__ import annotations

import json
import logging
import sys
import traceback
from contextvars import ContextVar
from datetime import UTC, datetime

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)

FIELDS = frozenset(
    {
        "method",
        "route",
        "status",
        "duration_ms",
        "operation_id",
        "client_id",
        "provider",
        "model",
        "category",
        "reason",
        "event_type",
    }
)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line: dict[str, object] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
            "request_id": request_id.get(),
            "correlation_id": correlation_id.get(),
        }
        line |= {key: value for key, value in vars(record).items() if key in FIELDS}
        if record.exc_info and record.exc_info[0] is not None:
            # Type and place only: the message of an exception can contain input or credentials.
            line["error_type"] = record.exc_info[0].__name__
            frames = traceback.extract_tb(record.exc_info[2])
            line["error_at"] = [f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno}" for f in frames[-5:]]
        return json.dumps(line, ensure_ascii=False, default=str)


def configure(level: str) -> None:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for name in ("httpx", "httpcore", "sqlalchemy.engine"):  # they log addresses and values
        logging.getLogger(name).setLevel(logging.WARNING)
