from __future__ import annotations

import json
import logging

from wanger_ai.core.logging import JsonFormatter


def test_only_allowed_fields_and_no_exception_text() -> None:
    record = logging.LogRecord("x", logging.ERROR, __file__, 1, "failed", (), None)
    record.provider, record.prompt, record.authorization = "mock", "CANARY-1", "CANARY-2"
    try:
        raise ValueError("CANARY-3")
    except ValueError as error:
        record.exc_info = (type(error), error, error.__traceback__)
    written = JsonFormatter().format(record)
    line = json.loads(written)
    assert "CANARY" not in written
    assert (line["provider"], line["error_type"], line["event"]) == ("mock", "ValueError", "failed")
    assert line["error_at"][0].startswith("test_logging.py:")
    assert line["time"].endswith("+00:00")
