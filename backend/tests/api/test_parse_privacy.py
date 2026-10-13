"""Document content must reach the segments endpoint and nowhere else (ARCHITECTURE section 10).

Sentinel strings stand in for medical text and a patient-identifying filename. If the parse path
logs them, stores them in a run, or returns them from any endpoint but the one that serves the
document's own text, these tests fail.
"""

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from medatlas.document.service import parsers
from medatlas.document.type.segment import ParsedSegment, Parser
from medatlas.platform.config import Settings
from medatlas.platform.logging import JsonFormatter
from tests.api.helpers import API, created_document, run_worker, segments, start_parse

CONTENT_SENTINEL = "SENTINEL-DIAGNOSIS-TEXT"
FILENAME_SENTINEL = "SENTINEL-PATIENT-NAME"
CONTENT = f"SYNTHETIC. {CONTENT_SENTINEL}\n\nSecond paragraph.".encode()


def _logged(caplog: pytest.LogCaptureFixture) -> str:
    formatter = JsonFormatter()
    return "\n".join(
        formatter.format(record) for record in caplog.records if record.name.startswith("medatlas")
    )


def _assert_clean(*texts: str) -> None:
    for text in texts:
        assert CONTENT_SENTINEL not in text
        assert FILENAME_SENTINEL not in text


def test_parsing_logs_no_content_and_no_filenames(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    document = created_document(app_client, CONTENT, f"{FILENAME_SENTINEL}.txt")
    run = start_parse(app_client, document)
    run_worker(app_client)
    runs = app_client.get(f"{API}/processing-runs")
    one_run = app_client.get(f"{API}/processing-runs/{run.json()['id']}")

    output = _logged(caplog)
    assert "run succeeded" in output
    assert "parse completed" in output  # the worker did log; it just logged identifiers and counts
    _assert_clean(output, run.text, runs.text, one_run.text)


def test_only_the_segments_endpoint_returns_the_documents_text(app_client: TestClient) -> None:
    document = created_document(app_client, CONTENT, f"{FILENAME_SENTINEL}.txt")
    start_parse(app_client, document)
    run_worker(app_client)
    served = segments(app_client, document)
    assert CONTENT_SENTINEL in served.text  # this is where the document's own text belongs
    assert FILENAME_SENTINEL not in served.text  # the filename is not part of the parsed text


def test_a_run_that_fails_because_the_file_changed_leaks_nothing(
    app_client: TestClient, writable_settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    document = created_document(app_client, CONTENT, f"{FILENAME_SENTINEL}.txt")
    run_id = start_parse(app_client, document).json()["id"]
    stored = next(p for p in Path(writable_settings.storage_dir).rglob("*") if p.is_file())
    stored.chmod(0o644)
    stored.write_bytes(b"SENTINEL-TAMPERED-BYTES")
    caplog.set_level(logging.DEBUG)

    run_worker(app_client)

    run = app_client.get(f"{API}/processing-runs/{run_id}")
    output = _logged(caplog)
    assert run.json()["error_code"] == "source_unavailable"
    assert "run failed" in output
    _assert_clean(output, run.text)
    assert "SENTINEL-TAMPERED-BYTES" not in output + run.text


def test_a_parser_that_crashes_with_the_documents_text_in_its_error_leaks_nothing(
    app_client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def crash(data: bytes) -> list[ParsedSegment]:
        raise RuntimeError(f"could not parse {data.decode()}")

    broken = Parser(name="plain_text", version="1", parse=crash)
    monkeypatch.setitem(parsers.PARSERS, "text/plain", broken)
    document = created_document(app_client, CONTENT, f"{FILENAME_SENTINEL}.txt")
    run_id = start_parse(app_client, document).json()["id"]
    caplog.set_level(logging.DEBUG)

    run_worker(app_client)

    runs = app_client.get(f"{API}/processing-runs", params={"limit": 100})
    first = app_client.get(f"{API}/processing-runs/{run_id}")
    output = _logged(caplog)
    assert first.json()["error_code"] == "internal_error"
    assert "stage raised an unexpected error" in output
    _assert_clean(output, first.text, runs.text)
