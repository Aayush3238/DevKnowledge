"""Structured logging contract."""

from __future__ import annotations

import json
import logging

from devknowledge.shared.logging import JsonFormatter, request_id_var


def test_formatter_emits_json_with_correlation_id() -> None:
    token = request_id_var.set("req-42")
    try:
        record = logging.LogRecord(
            name="devknowledge.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="hello %s",
            args=("world",),
            exc_info=None,
        )
        record.method = "GET"
        payload = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)

    assert payload["message"] == "hello world"
    assert payload["request_id"] == "req-42"
    assert payload["method"] == "GET"
    assert payload["level"] == "INFO"
