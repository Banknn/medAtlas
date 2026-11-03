"""Request helpers for API tests."""

from typing import Any

import httpx2
from fastapi import FastAPI
from fastapi.testclient import TestClient

from medatlas.document.service import parse_service
from medatlas.processing.service import worker_service
from medatlas.processing.type.run import Stage, StageHandler
from medatlas.search.service import chunk_service, embed_stage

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


def run_worker(
    client: TestClient, extract: Stage[Any] | None = None, normalize: Stage[Any] | None = None
) -> int:
    """Run the worker over the app's own database until nothing is queued. Returns runs executed.

    The worker does `parse`, `chunk`, and `embed` runs (the app's own embedder, the fake); give it
    an `extract` or a `normalize` stage (built with a scripted model) to make it do extractions or
    normalizations too.
    """
    app: FastAPI = client.app  # type: ignore[assignment]
    handlers: dict[str, Stage[Any] | StageHandler] = {
        "parse": parse_service.stage_handler(app.state.blob_store),
        "chunk": chunk_service.stage_handler(),
        "embed": embed_stage.make_stage(app.state.embedder),
    }
    if extract is not None:
        handlers["extract"] = extract
    if normalize is not None:
        handlers["normalize"] = normalize
    executed = 0
    while worker_service.run_next(app.state.db, handlers):
        executed += 1
    return executed


def start_parse(client: TestClient, document: dict[str, Any]) -> httpx2.Response:
    version_id = document["latest_version"]["id"]
    return client.post(f"{API}/documents/{document['id']}/versions/{version_id}/parse")


def segments(client: TestClient, document: dict[str, Any], **params: Any) -> httpx2.Response:
    version_id = document["latest_version"]["id"]
    return client.get(
        f"{API}/documents/{document['id']}/versions/{version_id}/segments", params=params
    )


def start_extract(client: TestClient, document: dict[str, Any]) -> httpx2.Response:
    version_id = document["latest_version"]["id"]
    return client.post(f"{API}/documents/{document['id']}/versions/{version_id}/extract")


def facts(client: TestClient, document: dict[str, Any], **params: Any) -> httpx2.Response:
    version_id = document["latest_version"]["id"]
    return client.get(
        f"{API}/documents/{document['id']}/versions/{version_id}/facts", params=params
    )


def start_normalize(client: TestClient, document: dict[str, Any]) -> httpx2.Response:
    version_id = document["latest_version"]["id"]
    return client.post(f"{API}/documents/{document['id']}/versions/{version_id}/normalize")


def mappings(client: TestClient, document: dict[str, Any], **params: Any) -> httpx2.Response:
    version_id = document["latest_version"]["id"]
    return client.get(
        f"{API}/documents/{document['id']}/versions/{version_id}/mappings", params=params
    )


def start_chunk(client: TestClient, document: dict[str, Any]) -> httpx2.Response:
    version_id = document["latest_version"]["id"]
    return client.post(f"{API}/documents/{document['id']}/versions/{version_id}/chunk")


def start_embed(client: TestClient, document: dict[str, Any]) -> httpx2.Response:
    version_id = document["latest_version"]["id"]
    return client.post(f"{API}/documents/{document['id']}/versions/{version_id}/embed")


def search(client: TestClient, subject_id: str, q: str, **params: Any) -> httpx2.Response:
    return client.get(f"{API}/subjects/{subject_id}/search", params={"q": q, **params})
