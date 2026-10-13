"""Extraction and the facts it leaves, through the HTTP API with a scripted model."""

from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from medatlas.extraction.service import extract_stage
from medatlas.platform.config import Settings
from medatlas.processing.type.run import Stage
from tests.api.conftest import make_client
from tests.api.helpers import (
    API,
    assign,
    create_subject,
    created_document,
    facts,
    run_worker,
    start_extract,
    start_parse,
)
from tests.extraction_support import ScriptedModel, always, proposal, reply

NOTE = (
    b"SYNTHETIC. The patient has type 2 diabetes mellitus.\n\n"
    b"She denies chest pain.\n\n"
    b"Her mother had breast cancer."
)
RECORDED_MODEL = "recorded-model-1"  # what the default (replay) settings record for a run
DIABETES = proposal("p1", "type 2 diabetes mellitus")
CHEST_PAIN = proposal("p2", "denies chest pain", "chest pain", polarity="negated")
BREAST_CANCER = proposal(
    "p3", "mother had breast cancer", "breast cancer", experiencer="family_member"
)


def _stage(model: ScriptedModel) -> Stage[Any]:
    return extract_stage.make_stage(model, model=RECORDED_MODEL)


def _model(*proposals: dict[str, str]) -> ScriptedModel:
    return always(reply(*proposals), name="replay")


def _ready(client: TestClient, *, assigned: bool = True) -> dict[str, Any]:
    """A document, assigned to a subject unless told otherwise, and parsed."""
    document = created_document(client, NOTE)
    if assigned:
        subject = create_subject(client, "SYN-0001")
        assert assign(client, document["id"], subject["id"]).status_code == 201
    assert start_parse(client, document).status_code == 202
    assert run_worker(client) == 1
    return document


def _run(client: TestClient, run_id: str) -> dict[str, Any]:
    body: dict[str, Any] = client.get(f"{API}/processing-runs/{run_id}").json()
    return body


# --- asking for an extraction -------------------------------------------------------------------


def test_asking_for_an_extraction_queues_a_run_and_answers_202(app_client: TestClient) -> None:
    document = _ready(app_client)
    parse_run_id = app_client.get(f"{API}/processing-runs", params={"stage": "parse"}).json()[
        "items"
    ][0]["id"]

    response = start_extract(app_client, document)

    assert response.status_code == 202
    run = response.json()
    assert (run["stage"], run["status"], run["attempt"]) == ("extract", "queued", 1)
    assert run["document_version_id"] == document["latest_version"]["id"]
    assert (run["component_name"], run["component_version"]) == ("extract_conditions", "1")
    assert (run["provider"], run["model"]) == ("replay", RECORDED_MODEL)
    assert run["parent_run_id"] == parse_run_id
    assert (
        run["proposals_accepted"],
        run["proposals_corroborated"],
        run["proposals_rejected"],
    ) == (
        None,
        None,
        None,
    )


def test_asking_for_an_extraction_calls_no_model_and_stores_no_facts(
    app_client: TestClient,
) -> None:
    document = _ready(app_client)
    start_extract(app_client, document)
    assert facts(app_client, document).json() == {"items": [], "next_cursor": None}


def test_asking_again_gives_the_same_run_and_200_once_it_is_done(app_client: TestClient) -> None:
    document = _ready(app_client)
    first = start_extract(app_client, document)
    again = start_extract(app_client, document)
    assert (again.status_code, again.json()["id"]) == (202, first.json()["id"])

    assert run_worker(app_client, _stage(_model(DIABETES))) == 1
    done = start_extract(app_client, document)
    assert (done.status_code, done.json()["id"]) == (200, first.json()["id"])
    assert done.json()["status"] == "succeeded"


def test_the_finished_run_reports_how_many_proposals_were_accepted_and_rejected(
    app_client: TestClient,
) -> None:
    document = _ready(app_client)
    run_id = start_extract(app_client, document).json()["id"]
    model = _model(DIABETES, CHEST_PAIN, proposal("p1", "SENTINEL-NOT-IN-NOTE"))
    run_worker(app_client, _stage(model))

    run = _run(app_client, run_id)
    assert (run["status"], run["error_code"]) == ("succeeded", None)
    assert (
        run["proposals_accepted"],
        run["proposals_corroborated"],
        run["proposals_rejected"],
    ) == (
        2,
        0,
        1,
    )


def test_extraction_is_refused_for_a_document_without_a_subject(app_client: TestClient) -> None:
    document = _ready(app_client, assigned=False)
    response = start_extract(app_client, document)
    assert response.status_code == 409
    assert response.json()["code"] == "subject_required"
    runs = app_client.get(f"{API}/processing-runs", params={"stage": "extract"}).json()
    assert runs["items"] == []


def test_extraction_is_refused_for_a_version_that_is_not_parsed(app_client: TestClient) -> None:
    document = created_document(app_client, NOTE)
    subject = create_subject(app_client, "SYN-0002")
    assign(app_client, document["id"], subject["id"])
    response = start_extract(app_client, document)
    assert (response.status_code, response.json()["code"]) == (409, "parse_required")


def test_extraction_of_something_that_does_not_exist_is_404(app_client: TestClient) -> None:
    document = _ready(app_client)
    unknown = "5f0d1c64-0a35-4f1c-9a8e-2f6b1c7d9e10"
    missing_document = app_client.post(f"{API}/documents/{unknown}/versions/{unknown}/extract")
    missing_version = app_client.post(
        f"{API}/documents/{document['id']}/versions/{unknown}/extract"
    )
    assert (missing_document.status_code, missing_document.json()["code"]) == (
        404,
        "document_not_found",
    )
    assert (missing_version.status_code, missing_version.json()["code"]) == (
        404,
        "document_version_not_found",
    )


@pytest.fixture
def unconfigured_client(writable_settings: Settings) -> Iterator[TestClient]:
    """An app set to use the Anthropic provider but given no model name."""
    yield from make_client(replace(writable_settings, ai_provider="anthropic", ai_model=None))


def test_extraction_says_so_when_no_model_is_configured(unconfigured_client: TestClient) -> None:
    document = _ready(unconfigured_client)
    response = start_extract(unconfigured_client, document)
    assert (response.status_code, response.json()["code"]) == (503, "provider_not_configured")
    runs = unconfigured_client.get(f"{API}/processing-runs", params={"stage": "extract"})
    assert runs.json()["items"] == []


# --- reading facts ------------------------------------------------------------------------------


def test_every_fact_is_shown_with_its_origin_state_certainty_and_evidence(
    app_client: TestClient,
) -> None:
    document = _ready(app_client)
    run_id = start_extract(app_client, document).json()["id"]
    run_worker(app_client, _stage(_model(DIABETES, CHEST_PAIN, BREAST_CANCER)))

    response = facts(app_client, document)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    page = response.json()
    assert page["next_cursor"] is None
    assert [f["condition_text"] for f in page["items"]] == [
        "type 2 diabetes mellitus",
        "chest pain",
        "breast cancer",
    ]
    for fact in page["items"]:
        assert fact["origin"] == "ai_extracted"
        assert fact["verification_state"] == "unverified"
        assert fact["fact_type"] == "condition"
        assert fact["certainty"] in {"stated", "hedged", "unknown"}
        assert fact["producer"]["run_id"] == run_id
        assert (fact["producer"]["provider"], fact["producer"]["model"]) == (
            "replay",
            RECORDED_MODEL,
        )
        (evidence,) = fact["evidence"]
        assert (
            evidence["segment_text"][evidence["start_offset"] : evidence["end_offset"]]
            == (evidence["quote"])
        )
    chest_pain = page["items"][1]
    assert (chest_pain["polarity"], chest_pain["modality"]) == ("negated", "actual")
    assert page["items"][2]["experiencer"] == "family_member"


def test_a_version_that_was_not_extracted_has_an_empty_list_not_an_error(
    app_client: TestClient,
) -> None:
    document = _ready(app_client)
    response = facts(app_client, document)
    assert (response.status_code, response.json()["items"]) == (200, [])


def test_facts_of_something_that_does_not_exist_are_404(app_client: TestClient) -> None:
    document = _ready(app_client)
    unknown = "5f0d1c64-0a35-4f1c-9a8e-2f6b1c7d9e10"
    response = app_client.get(f"{API}/documents/{document['id']}/versions/{unknown}/facts")
    assert (response.status_code, response.json()["code"]) == (404, "document_version_not_found")


def test_facts_are_paged_in_a_stable_order_and_a_bad_cursor_is_refused(
    app_client: TestClient,
) -> None:
    document = _ready(app_client)
    start_extract(app_client, document)
    run_worker(app_client, _stage(_model(DIABETES, CHEST_PAIN, BREAST_CANCER)))

    first = facts(app_client, document, limit=2).json()
    assert len(first["items"]) == 2
    assert first["next_cursor"] is not None
    second = facts(app_client, document, limit=2, cursor=first["next_cursor"]).json()
    assert [f["condition_text"] for f in second["items"]] == ["breast cancer"]
    assert second["next_cursor"] is None

    for bad in ({"cursor": "abc"}, {"cursor": "-1"}, {"limit": 0}, {"limit": 201}):
        refused = facts(app_client, document, **bad)
        assert refused.status_code == 422, bad


def test_one_fact_can_be_read_by_id_and_an_unknown_one_is_404(app_client: TestClient) -> None:
    document = _ready(app_client)
    start_extract(app_client, document)
    run_worker(app_client, _stage(_model(DIABETES)))
    listed = facts(app_client, document).json()["items"][0]

    one = app_client.get(f"{API}/facts/{listed['id']}")
    assert one.status_code == 200
    assert one.json() == listed
    assert one.headers["cache-control"] == "private, no-store"

    missing = app_client.get(f"{API}/facts/5f0d1c64-0a35-4f1c-9a8e-2f6b1c7d9e10")
    assert (missing.status_code, missing.json()["code"]) == (404, "fact_not_found")


def test_there_is_no_endpoint_to_change_or_verify_a_fact(app_client: TestClient) -> None:
    """Verification is a later milestone; nothing here can mark a fact as verified."""
    document = _ready(app_client)
    start_extract(app_client, document)
    run_worker(app_client, _stage(_model(DIABETES)))
    fact = facts(app_client, document).json()["items"][0]
    for method in ("put", "patch", "delete", "post"):
        response = getattr(app_client, method)(f"{API}/facts/{fact['id']}")
        assert response.status_code in {404, 405}, method
    assert app_client.get(f"{API}/facts/{fact['id']}").json()["verification_state"] == "unverified"


# --- failures show a code and nothing else ------------------------------------------------------


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        ("not json at all", "model_output_invalid"),
        ('{"conditions": "none"}', "model_output_invalid"),
    ],
)
def test_a_failed_run_shows_only_a_code_and_leaves_no_facts(
    app_client: TestClient, answer: str, code: str
) -> None:
    document = _ready(app_client)
    run_id = start_extract(app_client, document).json()["id"]
    run_worker(app_client, _stage(always(answer, name="replay")))

    runs = app_client.get(f"{API}/processing-runs", params={"stage": "extract"}).json()["items"]
    failed = next(r for r in runs if r["id"] == run_id)
    assert (failed["status"], failed["error_code"]) == ("failed", code)
    assert facts(app_client, document).json()["items"] == []


# --- reassignment ---------------------------------------------------------------------------------


def test_a_document_with_facts_cannot_be_given_another_subject(app_client: TestClient) -> None:
    document = _ready(app_client)
    other = create_subject(app_client, "SYN-0003")
    start_extract(app_client, document)
    run_worker(app_client, _stage(_model(DIABETES)))

    response = assign(app_client, document["id"], other["id"], action="reassign", reason="Oops")
    assert response.status_code == 409
    assert response.json()["code"] == "document_has_derived_data"
    history = app_client.get(f"{API}/documents/{document['id']}/assignments").json()["items"]
    assert [entry["action"] for entry in history] == ["assign"]  # nothing was recorded


def test_a_parsed_but_unextracted_document_can_still_be_reassigned(app_client: TestClient) -> None:
    document = _ready(app_client)
    other = create_subject(app_client, "SYN-0004")
    response = assign(app_client, document["id"], other["id"], action="reassign", reason="Moved")
    assert response.status_code == 201
