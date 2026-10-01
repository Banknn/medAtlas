import json
import logging

import pytest
from fastapi.testclient import TestClient

from medatlas.platform.logging import JsonFormatter


def _rendered(records: list[logging.LogRecord]) -> str:
    """Render the application's own log records (not the HTTP test client's) as emitted."""
    formatter = JsonFormatter()
    return "\n".join(
        formatter.format(record) for record in records if record.name.startswith("medatlas")
    )


def test_access_log_never_contains_query_strings_headers_or_bodies(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    client.get(
        "/api/v1/health?patient=SENTINEL-QUERY",
        headers={"X-Note": "SENTINEL-HEADER", "Authorization": "Bearer SENTINEL-TOKEN"},
    )
    client.post("/_test/echo?q=SENTINEL-QUERY-2", json={"age": "SENTINEL-BODY"})
    output = _rendered(caplog.records)
    assert "request completed" in output
    for sentinel in ("SENTINEL-QUERY", "SENTINEL-HEADER", "SENTINEL-TOKEN", "SENTINEL-BODY"):
        assert sentinel not in output


def test_unhandled_exception_is_logged_with_class_and_frames_only(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    client.get("/_test/boom")
    output = _rendered(caplog.records)
    assert "SENTINEL-EXCEPTION-MESSAGE" not in output
    entries = [json.loads(line) for line in output.splitlines()]
    errors = [e for e in entries if e["message"] == "unhandled exception"]
    assert errors
    assert errors[0]["exception"]["type"] == "builtins.RuntimeError"
