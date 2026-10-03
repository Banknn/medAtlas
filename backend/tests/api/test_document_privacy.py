"""Document content and filenames must never leak into logs or error responses.

Sentinel strings stand in for medical text and a patient-identifying filename. If any code path
logs or echoes them, these tests fail (docs/ARCHITECTURE.md section 10, AGENTS.md section 10).
"""

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from medatlas.platform.config import Settings
from medatlas.platform.logging import JsonFormatter
from tests.api.helpers import API, assign, create_subject, created_document, upload_document

CONTENT_SENTINEL = "SENTINEL-DIAGNOSIS-TEXT"
FILENAME_SENTINEL = "SENTINEL-PATIENT-NAME"
CONTENT = f"SYNTHETIC. {CONTENT_SENTINEL}".encode()
FILENAME = f"{FILENAME_SENTINEL}.txt"


def _logged(caplog: pytest.LogCaptureFixture) -> str:
    formatter = JsonFormatter()
    return "\n".join(
        formatter.format(record) for record in caplog.records if record.name.startswith("medatlas")
    )


def _assert_no_sentinels(text: str) -> None:
    assert CONTENT_SENTINEL not in text
    assert FILENAME_SENTINEL not in text


def test_normal_operations_log_no_content_and_no_filenames(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    subject = create_subject(app_client)
    document = created_document(app_client, CONTENT, FILENAME)
    version_id = document["latest_version"]["id"]
    app_client.get(f"{API}/documents")
    app_client.get(f"{API}/documents/{document['id']}")
    app_client.get(f"{API}/documents/{document['id']}/versions/{version_id}/content")
    assign(app_client, document["id"], subject["id"])
    output = _logged(caplog)
    assert "request completed" in output  # the access log did run
    _assert_no_sentinels(output)


def test_refused_uploads_log_and_answer_without_echoing_the_file(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    unsupported = upload_document(app_client, CONTENT, FILENAME, "application/pdf")
    binary = upload_document(app_client, CONTENT + b"\x00", FILENAME, "text/plain")
    empty = upload_document(app_client, b"", FILENAME, "text/plain")
    for response in (unsupported, binary, empty):
        assert response.status_code in {415, 422}
        _assert_no_sentinels(response.text)
    _assert_no_sentinels(_logged(caplog))


def test_a_failed_integrity_check_logs_identifiers_only(
    app_client: TestClient, writable_settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    document = created_document(app_client, CONTENT, FILENAME)
    stored = next(p for p in Path(writable_settings.storage_dir).rglob("*") if p.is_file())
    stored.chmod(0o644)
    stored.write_bytes(b"SENTINEL-TAMPERED-BYTES")
    caplog.set_level(logging.DEBUG)

    version_id = document["latest_version"]["id"]
    response = app_client.get(f"{API}/documents/{document['id']}/versions/{version_id}/content")
    assert response.status_code == 500

    output = _logged(caplog)
    assert "stored document content failed verification" in output
    assert version_id in output  # identifiers are what the log is for
    _assert_no_sentinels(output + response.text)
    assert "SENTINEL-TAMPERED-BYTES" not in output + response.text


def test_validation_errors_on_upload_do_not_echo_form_values(app_client: TestClient) -> None:
    response = upload_document(
        app_client, CONTENT, FILENAME, document_type=f"{CONTENT_SENTINEL}-TYPE"
    )
    assert response.status_code == 422
    _assert_no_sentinels(response.text)
    assert CONTENT_SENTINEL not in response.text
