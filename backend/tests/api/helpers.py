"""Request helpers for API tests."""

from typing import Any

import httpx2
from fastapi.testclient import TestClient

API = "/api/v1"


def create_subject(client: TestClient, label: str = "SYN-0001", **body: Any) -> dict[str, Any]:
    response = client.post(f"{API}/subjects", json={"display_label": label, **body})
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


def upload_document(
    client: TestClient,
    content: bytes = b"SYNTHETIC. Discharge summary text.",
    filename: str = "summary.txt",
    content_type: str | None = "text/plain",
    **form: Any,
) -> httpx2.Response:
    """Upload a new document. Form values left out of `form` are left out of the request."""
    return client.post(
        f"{API}/documents",
        files={"file": (filename, content, content_type)},
        data={key: str(value) for key, value in form.items() if value is not None},
    )


def created_document(client: TestClient, *args: Any, **kwargs: Any) -> dict[str, Any]:
    """Upload a new document and return it, failing the test unless it was created."""
    response = upload_document(client, *args, **kwargs)
    assert response.status_code == 201, response.text
    document: dict[str, Any] = response.json()
    return document


def upload_version(
    client: TestClient,
    document_id: str,
    content: bytes,
    filename: str = "revised.txt",
    content_type: str = "text/plain",
) -> httpx2.Response:
    return client.post(
        f"{API}/documents/{document_id}/versions",
        files={"file": (filename, content, content_type)},
    )


def assign(
    client: TestClient,
    document_id: str,
    subject_id: str,
    action: str = "assign",
    reason: str | None = None,
) -> httpx2.Response:
    body: dict[str, Any] = {"action": action, "subject_id": subject_id}
    if reason is not None:
        body["reason"] = reason
    return client.post(f"{API}/documents/{document_id}/assignments", json=body)


def history(client: TestClient, document_id: str) -> list[dict[str, Any]]:
    response = client.get(f"{API}/documents/{document_id}/assignments")
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items
