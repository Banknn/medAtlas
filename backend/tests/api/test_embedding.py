"""Embedding a version over HTTP (ADR-0025 D3, D12): the request, the run it queues, its refusals.

The application is built with the one embedder M12 has, the deterministic fake that compares
patterns of characters and is for tests.
"""

from typing import Any

from fastapi.testclient import TestClient

from tests.api.helpers import (
    API,
    assign,
    create_subject,
    created_document,
    run_worker,
    start_chunk,
    start_embed,
    start_parse,
)

NOTE = b"# Visit\n\nChest pain on exertion.\n\nNo fever. Blood pressure 148/92 mmHg."


def _chunked(client: TestClient, label: str = "SYN-0001") -> tuple[dict[str, Any], dict[str, Any]]:
    """A subject with one document: assigned, parsed, and chunked."""
    subject = create_subject(client, label)
    document = created_document(client, NOTE, "note.txt")
    assert assign(client, document["id"], subject["id"]).status_code == 201
    assert start_parse(client, document).status_code == 202
    assert run_worker(client) == 1
    assert start_chunk(client, document).status_code == 202
    assert run_worker(client) == 1
    return document, subject


def test_a_chunked_version_is_embedded_by_an_explicit_request(app_client: TestClient) -> None:
    document, _ = _chunked(app_client)
    queued = start_embed(app_client, document)
    assert queued.status_code == 202
    run = queued.json()
    assert (run["stage"], run["status"], run["attempt"]) == ("embed", "queued", 1)
    assert (run["provider"], run["model"]) == ("fake-embedding", "fake-char-pattern@1")
    assert run["component_name"] == "embed_chunks"
    assert start_embed(app_client, document).json()["id"] == run["id"]  # asking again: same run

    assert run_worker(app_client) == 1
    done = start_embed(app_client, document)
    assert (done.status_code, done.json()["status"], done.json()["id"]) == (
        200,
        "succeeded",
        run["id"],
    )


def test_the_run_can_be_read_and_listed_by_its_stage(app_client: TestClient) -> None:
    document, _ = _chunked(app_client)
    run = start_embed(app_client, document).json()
    one = app_client.get(f"{API}/processing-runs/{run['id']}")
    assert (one.status_code, one.json()["stage"]) == (200, "embed")
    listed = app_client.get(f"{API}/processing-runs", params={"stage": "embed"}).json()
    assert [r["id"] for r in listed["items"]] == [run["id"]]


def test_nothing_is_embedded_without_a_subject_or_a_chunk_run(app_client: TestClient) -> None:
    document = created_document(app_client, NOTE)  # unassigned
    assert start_embed(app_client, document).json()["code"] == "subject_required"
    subject = create_subject(app_client)
    assert assign(app_client, document["id"], subject["id"]).status_code == 201
    assert start_parse(app_client, document).status_code == 202
    assert run_worker(app_client) == 1  # parsed, not chunked
    refused = start_embed(app_client, document)
    assert (refused.status_code, refused.json()["code"]) == (409, "chunk_required")
    assert app_client.get(f"{API}/processing-runs", params={"stage": "embed"}).json()["items"] == []


def test_embedding_an_unknown_version_is_not_found(app_client: TestClient) -> None:
    document = created_document(app_client, NOTE)
    unknown = "00000000-0000-0000-0000-000000000000"
    response = app_client.post(f"{API}/documents/{document['id']}/versions/{unknown}/embed")
    assert (response.status_code, response.json()["code"]) == (404, "document_version_not_found")


def test_an_embedded_document_can_no_longer_be_reassigned(app_client: TestClient) -> None:
    document, _ = _chunked(app_client)
    other = create_subject(app_client, "SYN-0002")
    first = assign(app_client, document["id"], other["id"], "reassign", reason="Wrong subject")
    assert first.json()["code"] == "document_has_chunks"  # chunked, not yet embedded
    assert start_embed(app_client, document).status_code == 202
    assert run_worker(app_client) == 1
    refused = assign(app_client, document["id"], other["id"], "reassign", reason="Wrong subject")
    assert (refused.status_code, refused.json()["code"]) == (409, "document_has_embeddings")


def test_an_error_never_repeats_anything_the_caller_sent(app_client: TestClient) -> None:
    document = created_document(app_client, NOTE)
    refused = start_embed(app_client, document)
    assert "Visit" not in refused.text
    assert "Chest pain" not in refused.text
