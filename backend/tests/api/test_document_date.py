"""The optional document date recorded at upload (ADR-0017): recorded as given, never invented."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.helpers import API, created_document, upload_document

DATE = {"document_date": "2024-03-04", "document_date_precision": "day"}


def _documents(client: TestClient) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = client.get(f"{API}/documents").json()["items"]
    return items


def test_an_upload_without_a_date_has_none(app_client: TestClient) -> None:
    document = created_document(app_client)
    assert document["latest_version"]["document_date"] is None


@pytest.mark.parametrize(
    ("value", "precision"),
    [("2024", "year"), ("2024-03", "month"), ("2024-03-04", "day")],
)
def test_a_recorded_date_is_returned_with_its_precision(
    app_client: TestClient, value: str, precision: str
) -> None:
    document = created_document(app_client, document_date=value, document_date_precision=precision)
    expected = {"value": value, "precision": precision}
    assert document["latest_version"]["document_date"] == expected

    version_id = document["latest_version"]["id"]
    one = app_client.get(f"{API}/documents/{document['id']}/versions/{version_id}").json()
    assert one["document_date"] == expected
    listed = app_client.get(f"{API}/documents/{document['id']}/versions").json()["items"]
    assert [v["document_date"] for v in listed] == [expected]
    assert _documents(app_client)[0]["latest_version"]["document_date"] == expected


@pytest.mark.parametrize(
    "form",
    [
        {"document_date": "2024-03-04"},  # a value with no precision
        {"document_date_precision": "day"},  # a precision with no value
        {"document_date": "2024-03", "document_date_precision": "day"},  # does not fit
        {"document_date": "2024-02-30", "document_date_precision": "day"},  # not a real date
        {"document_date": "03/04/2024", "document_date_precision": "day"},
        {"document_date": "2999-01-01", "document_date_precision": "day"},  # in the future
    ],
)
def test_a_bad_date_is_refused_and_nothing_is_stored(
    app_client: TestClient, form: dict[str, Any]
) -> None:
    response = upload_document(app_client, **form)
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_document_date"
    assert _documents(app_client) == []


def test_an_unknown_precision_is_a_validation_error(app_client: TestClient) -> None:
    response = upload_document(
        app_client, document_date="2024-03-04", document_date_precision="decade"
    )
    assert response.status_code == 422
    assert _documents(app_client) == []


def test_a_new_version_carries_its_own_date(app_client: TestClient) -> None:
    document = created_document(app_client, **DATE)
    response = app_client.post(
        f"{API}/documents/{document['id']}/versions",
        files={"file": ("second.txt", b"SYNTHETIC. A second version.", "text/plain")},
        data={"document_date": "2024-05", "document_date_precision": "month"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["document_date"] == {"value": "2024-05", "precision": "month"}
    first = app_client.get(f"{API}/documents/{document['id']}/versions").json()["items"][0]
    assert first["document_date"] == {"value": "2024-03-04", "precision": "day"}  # unchanged


def test_a_new_version_without_a_date_does_not_borrow_the_previous_one(
    app_client: TestClient,
) -> None:
    document = created_document(app_client, **DATE)
    response = app_client.post(
        f"{API}/documents/{document['id']}/versions",
        files={"file": ("second.txt", b"SYNTHETIC. A second version.", "text/plain")},
    )
    assert response.status_code == 201
    assert response.json()["document_date"] is None


def test_repeating_the_same_bytes_cannot_add_or_change_a_date(app_client: TestClient) -> None:
    """A version is immutable: the existing version comes back with the date it already has."""
    content = b"SYNTHETIC. Same bytes."
    undated = created_document(app_client, content=content)
    response = app_client.post(
        f"{API}/documents/{undated['id']}/versions",
        files={"file": ("again.txt", content, "text/plain")},
        data=DATE,
    )
    assert response.status_code == 200
    assert response.json()["id"] == undated["latest_version"]["id"]
    assert response.json()["document_date"] is None

    dated = created_document(app_client, content=b"SYNTHETIC. Other bytes.", **DATE)
    response = app_client.post(
        f"{API}/documents/{dated['id']}/versions",
        files={"file": ("again.txt", b"SYNTHETIC. Other bytes.", "text/plain")},
        data={"document_date": "1999", "document_date_precision": "year"},
    )
    assert response.status_code == 200
    assert response.json()["document_date"] == {"value": "2024-03-04", "precision": "day"}


def test_a_bad_date_on_a_repeat_upload_is_still_refused(app_client: TestClient) -> None:
    content = b"SYNTHETIC. Same bytes."
    document = created_document(app_client, content=content)
    response = app_client.post(
        f"{API}/documents/{document['id']}/versions",
        files={"file": ("again.txt", content, "text/plain")},
        data={"document_date": "2024-03"},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_document_date"
