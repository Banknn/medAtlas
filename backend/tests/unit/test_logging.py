import json
import logging
import sys
from types import TracebackType

from medatlas.platform.logging import JsonFormatter

ExcInfo = (
    tuple[type[BaseException], BaseException, TracebackType | None] | tuple[None, None, None] | None
)


def _record(message: str, exc_info: ExcInfo = None) -> logging.LogRecord:
    return logging.LogRecord("medatlas.test", logging.INFO, __file__, 1, message, None, exc_info)


def test_output_is_one_json_object_with_expected_fields() -> None:
    record = _record("hello")
    record.fields = {"status": 200}
    entry = json.loads(JsonFormatter().format(record))
    assert entry["level"] == "INFO"
    assert entry["logger"] == "medatlas.test"
    assert entry["message"] == "hello"
    assert entry["status"] == 200
    assert entry["ts"].endswith("+00:00")


def test_exceptions_are_logged_without_their_message() -> None:
    try:
        raise ValueError("SENTINEL-MEDICAL-TEXT")
    except ValueError:
        record = _record("failed", exc_info=sys.exc_info())
    output = JsonFormatter().format(record)
    assert "SENTINEL-MEDICAL-TEXT" not in output
    entry = json.loads(output)
    assert entry["exception"]["type"] == "builtins.ValueError"
    assert entry["exception"]["frames"]


def test_extra_fields_cannot_overwrite_core_fields() -> None:
    record = _record("real message")
    record.fields = {"message": "spoofed", "level": "SPOOFED"}
    entry = json.loads(JsonFormatter().format(record))
    assert entry["message"] == "real message"
    assert entry["level"] == "INFO"
