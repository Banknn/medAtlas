"""The parse and processing-run endpoints, end to end: request a parse, run the worker, read it."""

from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient

from medatlas.platform.config import Settings
from tests.api.helpers import (
    API,
    assign,
    create_subject,
    created_document,
    run_worker,
    segments,
    start_parse,
)

MARKDOWN = b"# Visit\n\nFirst paragraph.\n\n## Plan\n\nSecond paragraph."


def _run(client: TestClient, run_id: str) -> dict[str, Any]:
    response = client.get(f"{API}/processing-runs/{run_id}")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


# --- asking for a parse -------------------------------------------------------------------------


def test_asking_for_a_parse_queues_a_run_and_answers_202(app_client: TestClient) -> None:
    document = created_document(app_client)
    response = start_parse(app_client, document)

    assert response.status_code == 202
    run = response.json()
    assert run["stage"] == "parse"
    assert run["status"] == "queued"
    assert run["attempt"] == 1
    assert run["retry_of_run_id"] is None
    assert run["document_version_id"] == document["latest_version"]["id"]
    assert (run["component_name"], run["component_version"]) == ("plain_text", "1")
    assert (run["started_at"], run["finished_at"], run["error_code"]) == (None, None, None)


def test_uploading_a_document_does_not_start_a_parse(app_client: TestClient) -> None:
    document = created_document(app_client)
    runs = app_client.get(
        f"{API}/processing-runs", params={"document_version_id": document["latest_version"]["id"]}
    )
    assert runs.json()["items"] == []


def test_asking_again_before_it_is_done_gives_the_same_run(app_client: TestClient) -> None:
    document = created_document(app_client)
    first = start_parse(app_client, document)
    again = start_parse(app_client, document)
    assert (again.status_code, again.json()["id"]) == (202, first.json()["id"])


def test_asking_after_it_is_done_gives_the_finished_run_with_200(app_client: TestClient) -> None:
    document = created_document(app_client)
    run_id = start_parse(app_client, document).json()["id"]
    assert run_worker(app_client) == 1

    again = start_parse(app_client, document)
    assert again.status_code == 200
    assert again.json()["id"] == run_id
    assert again.json()["status"] == "succeeded"
    assert run_worker(app_client) == 0  # nothing was queued


def test_a_document_without_a_subject_can_be_parsed(app_client: TestClient) -> None:
    document = created_document(app_client)
    assert document["subject_state"] == "unassigned"
    start_parse(app_client, document)
    run_worker(app_client)
    assert segments(app_client, document).status_code == 200


def test_a_parsed_document_can_still_be_assigned(app_client: TestClient) -> None:
    document = created_document(app_client)
    start_parse(app_client, document)
    run_worker(app_client)
    subject = create_subject(app_client)
    assert assign(app_client, document["id"], subject["id"]).status_code == 201


def test_unknown_documents_and_versions_cannot_be_parsed(app_client: TestClient) -> None:
    document = created_document(app_client)
    version_id = document["latest_version"]["id"]
    unknown_document = app_client.post(f"{API}/documents/{uuid4()}/versions/{version_id}/parse")
    unknown_version = app_client.post(f"{API}/documents/{document['id']}/versions/{uuid4()}/parse")
    assert (unknown_document.status_code, unknown_document.json()["code"]) == (
        404,
        "document_not_found",
    )
    assert (unknown_version.status_code, unknown_version.json()["code"]) == (
        404,
        "document_version_not_found",
    )
    assert unknown_version.headers["content-type"].startswith("application/problem+json")


def test_ids_that_are_not_ids_are_a_validation_error(app_client: TestClient) -> None:
    response = app_client.post(f"{API}/documents/not-an-id/versions/also-not/parse")
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


# --- following a run ----------------------------------------------------------------------------


def test_a_run_can_be_followed_from_queued_to_succeeded(app_client: TestClient) -> None:
    document = created_document(app_client)
    run_id = start_parse(app_client, document).json()["id"]
    assert _run(app_client, run_id)["status"] == "queued"

    run_worker(app_client)

    done = _run(app_client, run_id)
    assert done["status"] == "succeeded"
    assert done["started_at"] is not None
    assert done["finished_at"] is not None
    assert done["error_code"] is None


def test_an_unknown_run_is_not_found(app_client: TestClient) -> None:
    response = app_client.get(f"{API}/processing-runs/{uuid4()}")
    assert (response.status_code, response.json()["code"]) == (404, "processing_run_not_found")


def test_a_failed_run_says_why_with_a_code_and_nothing_else(
    app_client: TestClient, writable_settings: Settings
) -> None:
    document = created_document(app_client)
    run_id = start_parse(app_client, document).json()["id"]
    stored = next(p for p in Path(writable_settings.storage_dir).rglob("*") if p.is_file())
    stored.chmod(0o644)
    stored.write_bytes(b"tampered")

    run_worker(app_client)

    failed = _run(app_client, run_id)
    assert (failed["status"], failed["error_code"]) == ("failed", "source_unavailable")
    assert set(failed) == {
        "id",
        "stage",
        "document_version_id",
        "status",
        "attempt",
        "retry_of_run_id",
        "component_name",
        "component_version",
        "queued_at",
        "started_at",
        "finished_at",
        "error_code",
        "parent_run_id",
        "provider",
        "model",
        "proposals_accepted",
        "proposals_corroborated",
        "proposals_rejected",
    }
    assert segments(app_client, document).json()["code"] == "parse_not_found"


# --- listing runs -------------------------------------------------------------------------------


def test_the_runs_of_a_version_are_listed_newest_first_and_can_be_filtered(
    app_client: TestClient,
) -> None:
    first = created_document(app_client, b"first document")
    second = created_document(app_client, b"second document")
    run_a = start_parse(app_client, first).json()["id"]
    run_b = start_parse(app_client, second).json()["id"]

    everything = app_client.get(f"{API}/processing-runs").json()
    assert [r["id"] for r in everything["items"]] == [run_b, run_a]

    one = app_client.get(
        f"{API}/processing-runs",
        params={"document_version_id": first["latest_version"]["id"], "stage": "parse"},
    ).json()
    assert [r["id"] for r in one["items"]] == [run_a]
    assert one["next_cursor"] is None


def test_runs_are_paged(app_client: TestClient) -> None:
    runs = [
        start_parse(app_client, created_document(app_client, f"doc {n}".encode())).json()["id"]
        for n in range(3)
    ]
    first = app_client.get(f"{API}/processing-runs", params={"limit": 2}).json()
    assert [r["id"] for r in first["items"]] == [runs[2], runs[1]]
    assert first["next_cursor"] is not None

    rest = app_client.get(
        f"{API}/processing-runs", params={"limit": 2, "cursor": first["next_cursor"]}
    ).json()
    assert [r["id"] for r in rest["items"]] == [runs[0]]
    assert rest["next_cursor"] is None


def test_bad_run_list_parameters_are_validation_errors(app_client: TestClient) -> None:
    for params in (
        {"stage": "not_a_stage"},
        {"limit": 0},
        {"limit": 101},
        {"document_version_id": "x"},
    ):
        response = app_client.get(f"{API}/processing-runs", params=params)
        assert response.status_code == 422, params
    for stage in ("chunk", "embed"):
        assert app_client.get(f"{API}/processing-runs", params={"stage": stage}).status_code == 200
    bad_cursor = app_client.get(f"{API}/processing-runs", params={"cursor": "not-a-cursor"})
    assert (bad_cursor.status_code, bad_cursor.json()["code"]) == (422, "invalid_cursor")


# --- reading segments ---------------------------------------------------------------------------


def test_segments_cannot_be_read_before_a_parse_has_succeeded(app_client: TestClient) -> None:
    document = created_document(app_client)
    never = segments(app_client, document)
    assert (never.status_code, never.json()["code"]) == (404, "parse_not_found")
    start_parse(app_client, document)
    queued = segments(app_client, document)
    assert (queued.status_code, queued.json()["code"]) == (404, "parse_not_found")


def test_a_markdown_document_is_read_as_sections_and_paragraphs(app_client: TestClient) -> None:
    document = created_document(app_client, MARKDOWN, "note.md", "text/markdown")
    run_id = start_parse(app_client, document).json()["id"]
    run_worker(app_client)

    response = segments(app_client, document)
    assert response.status_code == 200
    body = response.json()
    assert body["parse_run"]["id"] == run_id
    assert (body["parse_run"]["component_name"], body["parse_run"]["status"]) == (
        "markdown",
        "succeeded",
    )
    assert body["next_cursor"] is None
    items = body["items"]
    assert [(s["kind"], s["ordinal"], s["path"], s["text"]) for s in items] == [
        ("section", 1, "s1", "Visit"),
        ("paragraph", 2, "s1/p1", "First paragraph."),
        ("section", 3, "s1/s1", "Plan"),
        ("paragraph", 4, "s1/s1/p1", "Second paragraph."),
    ]
    by_path = {s["path"]: s for s in items}
    assert by_path["s1"]["parent_id"] is None
    assert by_path["s1/p1"]["parent_id"] == by_path["s1"]["id"]
    assert by_path["s1/s1/p1"]["parent_id"] == by_path["s1/s1"]["id"]


def test_segments_are_never_cached(app_client: TestClient) -> None:
    document = created_document(app_client)
    start_parse(app_client, document)
    run_worker(app_client)
    assert segments(app_client, document).headers["cache-control"] == "private, no-store"


def test_segments_are_paged_in_reading_order(app_client: TestClient) -> None:
    content = "\n\n".join(f"Paragraph {n}." for n in range(1, 6)).encode()
    document = created_document(app_client, content)
    start_parse(app_client, document)
    run_worker(app_client)

    first = segments(app_client, document, limit=2).json()
    assert [s["path"] for s in first["items"]] == ["p1", "p2"]
    assert first["next_cursor"] is not None
    second = segments(app_client, document, limit=2, cursor=first["next_cursor"]).json()
    assert [s["path"] for s in second["items"]] == ["p3", "p4"]
    last = segments(app_client, document, limit=2, cursor=second["next_cursor"]).json()
    assert [s["path"] for s in last["items"]] == ["p5"]
    assert last["next_cursor"] is None


def test_bad_segment_parameters_are_refused(app_client: TestClient) -> None:
    document = created_document(app_client)
    start_parse(app_client, document)
    run_worker(app_client)
    assert segments(app_client, document, limit=0).status_code == 422
    assert segments(app_client, document, limit=501).status_code == 422
    assert segments(app_client, document, parse_run_id="x").status_code == 422
    bad = segments(app_client, document, cursor="abc")
    assert (bad.status_code, bad.json()["code"]) == (422, "invalid_cursor")


def test_a_named_parse_that_is_not_this_versions_is_not_found(app_client: TestClient) -> None:
    mine = created_document(app_client, b"mine")
    theirs = created_document(app_client, b"theirs")
    start_parse(app_client, mine)
    their_run = start_parse(app_client, theirs).json()["id"]
    run_worker(app_client)
    refused = segments(app_client, mine, parse_run_id=their_run)
    assert (refused.status_code, refused.json()["code"]) == (404, "parse_not_found")
    unknown = segments(app_client, mine, parse_run_id=str(uuid4()))
    assert (unknown.status_code, unknown.json()["code"]) == (404, "parse_not_found")


def test_segments_of_an_unknown_version_are_not_found(app_client: TestClient) -> None:
    document = created_document(app_client)
    response = app_client.get(f"{API}/documents/{document['id']}/versions/{uuid4()}/segments")
    assert (response.status_code, response.json()["code"]) == (404, "document_version_not_found")
