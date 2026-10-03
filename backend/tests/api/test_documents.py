import dataclasses
import hashlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from medatlas.platform.actor import LOCAL_USER_ID
from medatlas.platform.config import Settings
from tests.api.conftest import make_client
from tests.api.helpers import (
    API,
    assign,
    create_subject,
    created_document,
    history,
    upload_document,
    upload_version,
)

CONTENT = b"SYNTHETIC. Discharge summary text."


def _stored_files(settings: Settings) -> list[Path]:
    root = settings.storage_dir
    return sorted(p for p in root.rglob("*") if p.is_file()) if root.exists() else []


# --- uploading a new document -------------------------------------------------------------------


def test_an_upload_without_a_subject_is_retained_as_unassigned(app_client: TestClient) -> None:
    response = upload_document(app_client, CONTENT, "summary.txt")
    assert response.status_code == 201
    document = response.json()

    assert document["subject_state"] == "unassigned"
    assert document["subject_id"] is None
    assert document["subject_display_label"] is None
    assert document["document_type"] == "other"
    assert document["is_synthetic"] is True
    assert document["version_count"] == 1

    version = document["latest_version"]
    assert version["document_id"] == document["id"]
    assert version["version_number"] == 1
    assert version["content_hash"] == hashlib.sha256(CONTENT).hexdigest()
    assert version["media_type"] == "text/plain"
    assert version["size_bytes"] == len(CONTENT)
    assert version["original_filename"] == "summary.txt"
    assert version["ingested_by"] == str(LOCAL_USER_ID)  # the one actor, resolved in one place
    assert version["ingested_at"].endswith("Z")


def test_the_response_never_exposes_where_the_bytes_are_stored(app_client: TestClient) -> None:
    document = created_document(app_client)
    assert "storage" not in str(document)
    assert "sha256/" not in str(document)


def test_an_upload_with_a_subject_is_assigned_and_the_assignment_is_recorded(
    app_client: TestClient,
) -> None:
    subject = create_subject(app_client, "SYN-0001")
    document = created_document(
        app_client,
        subject_id=subject["id"],
        document_type="lab_report",
        source_description="  Synthetic lab report  ",
    )
    assert document["subject_state"] == "assigned"
    assert document["subject_id"] == subject["id"]
    assert document["subject_display_label"] == "SYN-0001"
    assert document["document_type"] == "lab_report"
    assert document["source_description"] == "Synthetic lab report"

    # Every change of ownership, including the first, is in the history.
    [entry] = history(app_client, document["id"])
    assert entry["action"] == "assign"
    assert entry["previous_subject_id"] is None
    assert entry["subject_id"] == subject["id"]
    assert entry["assigned_by"] == str(LOCAL_USER_ID)
    assert entry["reason"] is None


def test_an_unknown_subject_refuses_the_upload_and_stores_nothing(
    app_client: TestClient, writable_settings: Settings
) -> None:
    response = upload_document(app_client, subject_id=uuid4())
    assert response.status_code == 422
    assert response.json()["code"] == "subject_not_found"
    assert app_client.get(f"{API}/documents").json()["items"] == []
    assert _stored_files(writable_settings) == []


def test_a_blank_description_is_stored_as_none(app_client: TestClient) -> None:
    document = created_document(app_client, source_description="   ")
    assert document["source_description"] is None


@pytest.mark.parametrize(
    "form",
    [
        {"document_type": "prescription"},
        {"subject_id": "not-a-uuid"},
        {"source_description": "x" * 501},
    ],
)
def test_invalid_form_values_are_validation_errors(
    app_client: TestClient, form: dict[str, Any]
) -> None:
    response = upload_document(app_client, **form)
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_a_request_without_a_file_is_a_validation_error(app_client: TestClient) -> None:
    response = app_client.post(f"{API}/documents", data={"document_type": "note"})
    assert response.status_code == 422


def test_markdown_is_recognised_when_the_browser_sends_no_useful_type(
    app_client: TestClient,
) -> None:
    document = created_document(
        app_client, b"# Synthetic note", "note.md", content_type="application/octet-stream"
    )
    assert document["latest_version"]["media_type"] == "text/markdown"


@pytest.mark.parametrize(
    ("content", "filename", "content_type", "status", "code"),
    [
        (b"%PDF-1.7 synthetic", "report.pdf", "application/pdf", 415, "unsupported_media_type"),
        (b"abc\x00def", "note.txt", "text/plain", 415, "unsupported_media_type"),
        (b"\xff\xfe\xfa", "note.txt", "text/plain", 415, "unsupported_media_type"),
        (b"data", "archive.zip", "application/octet-stream", 415, "unsupported_media_type"),
        (b"", "empty.txt", "text/plain", 422, "empty_file"),
    ],
)
def test_unacceptable_uploads_are_refused_and_nothing_is_stored(
    app_client: TestClient,
    writable_settings: Settings,
    content: bytes,
    filename: str,
    content_type: str,
    status: int,
    code: str,
) -> None:
    response = upload_document(app_client, content, filename, content_type)
    assert response.status_code == status
    assert response.json()["code"] == code
    assert app_client.get(f"{API}/documents").json()["items"] == []
    assert _stored_files(writable_settings) == []


@pytest.fixture
def small_limit_client(writable_settings: Settings) -> Iterator[TestClient]:
    yield from make_client(dataclasses.replace(writable_settings, max_upload_bytes=100))


def test_a_file_over_the_size_limit_is_refused(
    small_limit_client: TestClient, writable_settings: Settings
) -> None:
    assert upload_document(small_limit_client, b"x" * 100).status_code == 201
    response = upload_document(small_limit_client, b"y" * 101)
    assert response.status_code == 413
    assert response.json()["code"] == "file_too_large"
    assert len(_stored_files(writable_settings)) == 1  # only the file that fit


def test_a_path_traversal_filename_is_neutralised_and_cannot_escape_the_store(
    app_client: TestClient, writable_settings: Settings
) -> None:
    document = created_document(app_client, filename="../../../../etc/passwd.txt")
    assert document["latest_version"]["original_filename"] == "passwd.txt"
    [stored] = _stored_files(writable_settings)
    assert writable_settings.storage_dir in stored.parents
    assert stored.name == hashlib.sha256(CONTENT).hexdigest()  # named by content, never by filename


def test_identical_bytes_uploaded_as_a_new_document_make_a_new_document(
    app_client: TestClient, writable_settings: Settings
) -> None:
    first = created_document(app_client)
    second = created_document(app_client)  # the documented remedy for a wrong assignment
    assert first["id"] != second["id"]
    assert first["latest_version"]["content_hash"] == second["latest_version"]["content_hash"]
    assert len(_stored_files(writable_settings)) == 1  # the bytes themselves are stored once


# --- versions and idempotent upload -------------------------------------------------------------


def test_new_bytes_become_the_next_version(app_client: TestClient) -> None:
    document = created_document(app_client)
    response = upload_version(app_client, document["id"], b"SYNTHETIC. Corrected text.")
    assert response.status_code == 201
    version = response.json()
    assert version["version_number"] == 2
    assert version["original_filename"] == "revised.txt"
    assert version["ingested_by"] == str(LOCAL_USER_ID)

    refreshed = app_client.get(f"{API}/documents/{document['id']}").json()
    assert refreshed["version_count"] == 2
    assert refreshed["latest_version"]["id"] == version["id"]


def test_uploading_the_same_bytes_again_returns_the_existing_version(
    app_client: TestClient, writable_settings: Settings
) -> None:
    document = created_document(app_client)
    response = upload_version(app_client, document["id"], CONTENT, filename="again.txt")
    assert response.status_code == 200  # nothing new was created
    assert response.json()["id"] == document["latest_version"]["id"]
    assert response.json()["version_number"] == 1

    assert app_client.get(f"{API}/documents/{document['id']}").json()["version_count"] == 1
    assert len(_stored_files(writable_settings)) == 1


def test_a_repeat_of_an_older_version_does_not_create_a_new_one(app_client: TestClient) -> None:
    document = created_document(app_client)
    upload_version(app_client, document["id"], b"second version")
    response = upload_version(app_client, document["id"], CONTENT)  # the first version's bytes
    assert response.status_code == 200
    assert response.json()["version_number"] == 1
    assert app_client.get(f"{API}/documents/{document['id']}").json()["version_count"] == 2


def test_adding_a_version_to_an_unknown_document_is_not_found(app_client: TestClient) -> None:
    response = upload_version(app_client, str(uuid4()), CONTENT)
    assert response.status_code == 404
    assert response.json()["code"] == "document_not_found"


def test_versions_are_listed_oldest_first(app_client: TestClient) -> None:
    document = created_document(app_client)
    upload_version(app_client, document["id"], b"second")
    upload_version(app_client, document["id"], b"third")
    items = app_client.get(f"{API}/documents/{document['id']}/versions").json()["items"]
    assert [item["version_number"] for item in items] == [1, 2, 3]


def test_a_version_is_found_only_under_its_own_document(app_client: TestClient) -> None:
    first, second = created_document(app_client), created_document(app_client, b"other bytes")
    version_id = first["latest_version"]["id"]
    assert app_client.get(f"{API}/documents/{first['id']}/versions/{version_id}").status_code == 200
    response = app_client.get(f"{API}/documents/{second['id']}/versions/{version_id}")
    assert response.status_code == 404
    assert response.json()["code"] == "document_version_not_found"


def test_unknown_documents_are_not_found_everywhere(app_client: TestClient) -> None:
    missing = uuid4()
    for path in (
        f"/documents/{missing}",
        f"/documents/{missing}/versions",
        f"/documents/{missing}/assignments",
    ):
        response = app_client.get(API + path)
        assert response.status_code == 404, path
        assert response.json()["code"] == "document_not_found"


# --- listing ------------------------------------------------------------------------------------


def test_listing_filters_by_subject_and_by_state(app_client: TestClient) -> None:
    subject = create_subject(app_client, "SYN-0001")
    other = create_subject(app_client, "SYN-0002")
    mine = created_document(app_client, b"mine", subject_id=subject["id"])
    created_document(app_client, b"theirs", subject_id=other["id"])
    loose = created_document(app_client, b"loose")

    def ids(**params: str) -> set[str]:
        items = app_client.get(f"{API}/documents", params=params).json()["items"]
        return {item["id"] for item in items}

    assert len(ids()) == 3
    assert ids(subject_id=subject["id"]) == {mine["id"]}
    assert ids(subject_state="unassigned") == {loose["id"]}
    assert len(ids(subject_state="assigned")) == 2


def test_listed_documents_show_their_subject_label_and_latest_version(
    app_client: TestClient,
) -> None:
    subject = create_subject(app_client, "SYN-0007")
    document = created_document(app_client, subject_id=subject["id"])
    upload_version(app_client, document["id"], b"a second version")
    [item] = app_client.get(f"{API}/documents").json()["items"]
    assert item["subject_display_label"] == "SYN-0007"
    assert item["version_count"] == 2
    assert item["latest_version"]["version_number"] == 2


def test_documents_are_listed_newest_first_and_can_be_paged(app_client: TestClient) -> None:
    ids = [created_document(app_client, f"document {i}".encode())["id"] for i in range(5)]
    seen: list[str] = []
    cursor: str | None = None
    for _ in range(10):
        params: dict[str, str | int] = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        page = app_client.get(f"{API}/documents", params=params).json()
        seen.extend(item["id"] for item in page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert seen == list(reversed(ids))


@pytest.mark.parametrize(
    "params",
    [{"subject_state": "proposed"}, {"subject_id": "nope"}, {"limit": 0}, {"cursor": "garbage"}],
)
def test_bad_listing_parameters_are_client_errors(
    app_client: TestClient, params: dict[str, str | int]
) -> None:
    assert app_client.get(f"{API}/documents", params=params).status_code == 422


# --- downloading the original -------------------------------------------------------------------


def _content_url(document: dict[str, object]) -> str:
    version = document["latest_version"]
    assert isinstance(version, dict)
    return f"{API}/documents/{document['id']}/versions/{version['id']}/content"


def test_the_original_bytes_are_returned_exactly_as_uploaded(app_client: TestClient) -> None:
    content = "SYNTHETIC. Line one.\r\nบรรทัดที่สอง\n".encode()
    document = created_document(app_client, content, "summary.txt")
    response = app_client.get(_content_url(document))
    assert response.status_code == 200
    assert response.content == content
    assert response.headers["content-type"].startswith("text/plain")
    assert 'filename="summary.txt"' in response.headers["content-disposition"]
    assert response.headers["content-disposition"].startswith("attachment")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "private, no-store"


def test_markdown_downloads_with_its_own_media_type(app_client: TestClient) -> None:
    document = created_document(app_client, b"# Synthetic", "note.md", "text/markdown")
    response = app_client.get(_content_url(document))
    assert response.headers["content-type"].startswith("text/markdown")


def test_a_non_ascii_filename_is_carried_safely_in_the_download_header(
    app_client: TestClient,
) -> None:
    document = created_document(app_client, CONTENT, 'บันทึก "ทดสอบ".txt')
    header = app_client.get(_content_url(document)).headers["content-disposition"]
    assert header.isascii()
    assert "filename*=UTF-8''" in header
    assert '"ทดสอบ"' not in header  # the quotes cannot break out of the header


def test_downloading_an_unknown_version_is_not_found(app_client: TestClient) -> None:
    document = created_document(app_client)
    response = app_client.get(f"{API}/documents/{document['id']}/versions/{uuid4()}/content")
    assert response.status_code == 404


def test_content_that_no_longer_matches_its_hash_is_never_served(
    app_client: TestClient, writable_settings: Settings
) -> None:
    document = created_document(app_client)
    [stored] = _stored_files(writable_settings)
    stored.chmod(0o644)
    stored.write_bytes(b"TAMPERED SENTINEL CONTENT")

    response = app_client.get(_content_url(document))
    assert response.status_code == 500
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "stored_content_unavailable"
    assert "TAMPERED" not in response.text


def test_content_missing_from_storage_is_reported_not_invented(
    app_client: TestClient, writable_settings: Settings
) -> None:
    document = created_document(app_client)
    [stored] = _stored_files(writable_settings)
    stored.unlink()
    response = app_client.get(_content_url(document))
    assert response.status_code == 500
    assert response.json()["code"] == "stored_content_unavailable"


def test_the_stored_file_is_what_was_uploaded(
    app_client: TestClient, writable_settings: Settings
) -> None:
    created_document(app_client, CONTENT)
    [stored] = _stored_files(writable_settings)
    assert stored.read_bytes() == CONTENT


def test_assigning_a_document_does_not_touch_its_stored_bytes(
    app_client: TestClient, writable_settings: Settings
) -> None:
    document = created_document(app_client)
    subject = create_subject(app_client)
    [stored] = _stored_files(writable_settings)
    before = stored.stat().st_mtime_ns
    assert assign(app_client, document["id"], subject["id"]).status_code == 201
    assert stored.stat().st_mtime_ns == before
    assert app_client.get(_content_url(document)).content == CONTENT
