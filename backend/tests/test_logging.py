"""Tests for structured JSON log formatting."""

from __future__ import annotations

import io
import json
import logging

from app.core.logging import JsonFormatter, configure_logging


def test_json_formatter_emits_structured_record() -> None:
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="codena.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="analysis_started",
        args=(),
        exc_info=None,
    )
    record.repository_id = 42
    payload = json.loads(formatter.format(record))
    assert payload["level"] == "INFO"
    assert payload["message"] == "analysis_started"
    assert payload["logger"] == "codena.test"
    assert payload["repository_id"] == 42
    assert "timestamp" in payload


def test_json_formatter_includes_exception() -> None:
    formatter = JsonFormatter()
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        import sys

        record = logging.LogRecord(
            name="codena.test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="failed",
            args=(),
            exc_info=sys.exc_info(),
        )
    payload = json.loads(formatter.format(record))
    assert "RuntimeError: boom" in payload["exception"]


def test_configure_logging_writes_to_provided_stream() -> None:
    stream = io.StringIO()
    configure_logging("INFO", stream=stream)
    logging.getLogger("codena.configure_test").info("hello")
    payload = json.loads(stream.getvalue().strip())
    assert payload["message"] == "hello"
