"""The terminology and mapping API, end to end through the real app, worker, and database.

A document is uploaded, parsed and extracted by the worker (with the offline replay stage),
terminology is loaded, the version is normalized by the worker with a scripted model, and a
reviewer reads and decides the mappings. The API never returns a mapping without its state and
method, a fact's own JSON is not changed by a mapping, and nothing a reviewer says reaches a log.
"""

import logging
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from medatlas.extraction.service import extract_stage, normalize_stage
from medatlas.terminology.service import loader
from tests.api.helpers import (
    API,
    assign,
    create_subject,
    created_document,
    facts,
    mappings,
    run_worker,
    start_extract,
    start_normalize,
    start_parse,
)
from tests.db.normalize_helpers import answering
from tests.extraction_support import (
    always,
    medication_proposal,
    observation_proposal,
    proposal,
    reply,
)

NOTE = (
    b"SYNTHETIC. The patient reports high blood pressure and SOB.\n\n"
    b"Glucose 90 mg/dL was measured.\n\n"
    b"She takes metformin 500 mg daily."
)
ANSWER = reply(
    proposal("p1", "high blood pressure"),
    proposal("p1", "SOB"),
    observations=(observation_proposal("p2", "Glucose 90 mg/dL", "Glucose", "90", unit="mg/dL"),),
    medications=(medication_proposal("p3", "metformin 500 mg daily", "metformin", dose="500 mg"),),
)
SAMPLE = "medatlas-sample"
REASON = "SENTINEL-MAPPING-REASON-5d2e"


def _load(client: TestClient) -> None:
    app: FastAPI = client.app  # type: ignore[assignment]
    for path in loader.DEFAULT_FILES:
        loader.load_system(app.state.db, loader.read_terminology_file(path))


def _extracted(client: TestClient) -> dict[str, Any]:
    document = created_document(client, NOTE, "note.txt")
    assert assign(client, document["id"], create_subject(client)["id"]).status_code == 201
    assert start_parse(client, document).status_code == 202
    assert run_worker(client) == 1
    assert start_extract(client, document).status_code == 202
    stage = extract_stage.make_stage(always(ANSWER, name="replay"), model="recorded-model-1")
    assert run_worker(client, stage) == 1
    return document


def _normalized(client: TestClient, model_says: dict[str, Any] | None = None) -> dict[str, Any]:
    """A document whose facts were extracted and whose wordings were normalized."""
    _load(client)
    document = _extracted(client)
    assert start_normalize(client, document).status_code == 202
    scripted = answering({"SOB": (SAMPLE, "COND-DYSPNOEA"), **(model_says or {})})
    scripted.name = "replay"
    stage = normalize_stage.make_stage(scripted, model="recorded-model-1")
    assert run_worker(client, normalize=stage) == 1
    return document


def _mappings(client: TestClient, document: dict[str, Any], **params: Any) -> list[dict[str, Any]]:
    response = mappings(client, document, **params)
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def _named(
    client: TestClient, document: dict[str, Any], text: str, **params: Any
) -> dict[str, Any]:
    for item in _mappings(client, document, **params):
        if item["source_text"] == text:
            return item
    raise AssertionError(f"no mapping for {text!r}")


def _item(client: TestClient, mapping_id: str) -> dict[str, Any]:
    response = client.get(f"{API}/review/mappings/{mapping_id}")
    assert response.status_code == 200, response.text
    item: dict[str, Any] = response.json()
    return item


def _decide(client: TestClient, mapping: dict[str, Any], **body: Any) -> Any:
    """A decision made as the page makes it: naming the decision number the review item showed."""
    body.setdefault("expected_decision_number", _item(client, mapping["id"])["decision_number"])
    return client.post(f"{API}/mappings/{mapping['id']}/decisions", json=body)


# --- what is loaded -----------------------------------------------------------------------------


def test_nothing_is_loaded_until_a_person_loads_it(app_client: TestClient) -> None:
    assert app_client.get(f"{API}/terminology/systems").json() == {"items": []}
    assert app_client.get(f"{API}/terminology/concepts").json() == {
        "items": [],
        "next_cursor": None,
    }


def test_the_loaded_systems_say_what_they_are(app_client: TestClient) -> None:
    _load(app_client)
    response = app_client.get(f"{API}/terminology/systems")
    assert response.status_code == 200
    systems = {s["code"]: s for s in response.json()["items"]}
    assert set(systems) == {"medatlas-sample", "ucum"}
    assert systems["medatlas-sample"]["kind"] == "local_sample"
    assert systems["ucum"]["kind"] == "external_subset"
    assert systems["medatlas-sample"]["concept_count"] == 47
    assert systems["ucum"]["concept_count"] == 52
    assert "no standard" in systems["medatlas-sample"]["license_note"]


def test_concepts_can_be_looked_up_by_wording_code_domain_and_system(
    app_client: TestClient,
) -> None:
    _load(app_client)
    found = app_client.get(f"{API}/terminology/concepts", params={"q": "HTN"}).json()["items"]
    assert [(e["concept"]["code"], e["concept"]["domain"]) for e in found] == [
        ("COND-HYPERTENSION", "condition")
    ]
    assert "high blood pressure" in found[0]["synonyms"]
    assert found[0]["concept"]["system"]["code"] == "medatlas-sample"
    units = app_client.get(f"{API}/terminology/concepts", params={"q": "mm hg"}).json()["items"]
    assert [e["concept"]["code"] for e in units] == ["mm[Hg]"]
    only = app_client.get(
        f"{API}/terminology/concepts", params={"domain": "unit", "system": "ucum", "limit": 5}
    ).json()
    assert len(only["items"]) == 5
    assert only["next_cursor"] is not None
    assert {e["concept"]["domain"] for e in only["items"]} == {"unit"}


def test_a_search_is_validated_and_a_bad_cursor_is_refused(app_client: TestClient) -> None:
    assert app_client.get(f"{API}/terminology/concepts", params={"domain": "x"}).status_code == 422
    assert app_client.get(f"{API}/terminology/concepts", params={"q": "x" * 101}).status_code == 422
    assert app_client.get(f"{API}/terminology/concepts", params={"limit": 0}).status_code == 422
    bad = app_client.get(f"{API}/terminology/concepts", params={"cursor": "nonsense"})
    assert (bad.status_code, bad.json()["code"]) == (422, "invalid_cursor")


# --- asking for a normalization -----------------------------------------------------------------


def test_a_normalization_is_refused_until_it_can_work(app_client: TestClient) -> None:
    document = _extracted(app_client)
    refused = start_normalize(app_client, document)
    assert (refused.status_code, refused.json()["code"]) == (409, "terminology_not_loaded")
    _load(app_client)
    other = created_document(app_client, NOTE, "unassigned.txt")
    assert start_normalize(app_client, other).json()["code"] == "subject_required"
    assigned = created_document(app_client, NOTE, "assigned.txt")
    assert assign(app_client, assigned["id"], create_subject(app_client, "SYN-0002")["id"])
    assert start_normalize(app_client, assigned).json()["code"] == "facts_required"
    missing = app_client.post(f"{API}/documents/{document['id']}/versions/{other['id']}/normalize")
    assert missing.status_code == 404


def test_asking_queues_a_run_and_asking_again_returns_it(app_client: TestClient) -> None:
    _load(app_client)
    document = _extracted(app_client)
    first = start_normalize(app_client, document)
    again = start_normalize(app_client, document)
    assert first.status_code == again.status_code == 202
    assert first.json()["id"] == again.json()["id"]
    run = first.json()
    assert (run["stage"], run["status"], run["component_name"]) == (
        "normalize",
        "queued",
        "normalize_terms",
    )
    scripted = answering({})
    scripted.name = "replay"
    stage = normalize_stage.make_stage(scripted, model="recorded-model-1")
    assert run_worker(app_client, normalize=stage) == 1
    done = start_normalize(app_client, document)
    assert (done.status_code, done.json()["status"]) == (200, "succeeded")
    polled = app_client.get(f"{API}/processing-runs/{run['id']}").json()
    assert polled["proposals_accepted"] == 4  # the rules mapped four; the model chose none for SOB
    assert polled["proposals_rejected"] == 0


# --- reading mappings ---------------------------------------------------------------------------


def test_a_versions_mappings_show_the_wording_beside_the_concept(app_client: TestClient) -> None:
    document = _normalized(app_client)
    response = mappings(app_client, document)
    assert response.status_code == 200
    assert (
        response.headers["cache-control"] == "private, no-store"
    )  # the wording is document content
    items = response.json()["items"]
    assert [i["source_text"] for i in items] == [
        "high blood pressure",
        "SOB",
        "Glucose",
        "mg/dL",
        "metformin",
    ]
    by_text = {i["source_text"]: i for i in items}
    sob = by_text["SOB"]
    assert (sob["method"], sob["verification_state"]) == ("ai_suggested", "unverified")
    assert sob["concept"]["code"] == "COND-DYSPNOEA"
    assert sob["concept"]["system"] == {
        "code": "medatlas-sample",
        "version": "1",
        "name": "MedAtlas sample concepts (local, not a standard)",
        "kind": "local_sample",
    }
    assert sob["run"]["component_name"] == "normalize_terms"
    assert (sob["fact_type"], sob["field"], sob["revision_number"]) == (
        "condition",
        "condition_text",
        1,
    )
    for item in items:
        assert "decision_number" not in item  # ADR-0018 D1: only the review item carries it
        assert item["verification_state"] == "unverified"


def test_a_unit_mapping_carries_the_converted_value_and_says_it_is_computed(
    app_client: TestClient,
) -> None:
    document = _normalized(app_client)
    unit = _named(app_client, document, "mg/dL")
    assert unit["concept"]["code"] == "mg/dL"
    # What was computed, from what: the stated number and the unit it was multiplied under.
    assert unit["quantity"] == {
        "value": "0.9",
        "unit": "g/L",
        "source_value": "90",
        "source_unit": "mg/dL",
    }
    assert _named(app_client, document, "Glucose")["quantity"] is None
    assert _named(app_client, document, "SOB")["quantity"] is None


def test_a_converted_value_is_not_offered_for_a_unit_mapping_that_was_rejected(
    app_client: TestClient,
) -> None:
    document = _normalized(app_client)
    unit = _named(app_client, document, "mg/dL")
    assert unit["quantity"] is not None
    assert _decide(app_client, unit, decision="reject", reason="not this unit").status_code == 201
    rejected = _named(app_client, document, "mg/dL", include_rejected="true")
    assert rejected["verification_state"] == "rejected"
    assert rejected["quantity"] is None
    review = _item(app_client, unit["id"])["mapping"]
    assert review["quantity"] is None
    assert review["source_text"] == "mg/dL"  # the document's own wording is untouched


def test_every_mapping_says_which_revision_of_its_fact_is_the_newest(
    app_client: TestClient,
) -> None:
    document = _normalized(app_client)
    items = _mappings(app_client, document)
    assert items
    for item in items:
        assert (item["revision_number"], item["current_revision_number"]) == (1, 1)


def test_the_facts_themselves_are_unchanged_by_being_mapped(app_client: TestClient) -> None:
    document = _normalized(app_client)
    for fact in facts(app_client, document).json()["items"]:
        assert "mapping" not in fact
        assert "concept" not in fact
        assert "decision_number" not in fact
        assert fact["verification_state"] == "unverified"


def test_a_version_is_paged_and_a_rejected_mapping_is_left_out_unless_asked_for(
    app_client: TestClient,
) -> None:
    document = _normalized(app_client)
    first = mappings(app_client, document, limit=2).json()
    second = mappings(app_client, document, limit=2, cursor=first["next_cursor"]).json()
    assert len(first["items"]) == len(second["items"]) == 2
    assert {i["id"] for i in first["items"]}.isdisjoint({i["id"] for i in second["items"]})

    sob = _named(app_client, document, "SOB")
    assert _decide(app_client, sob, decision="reject", reason="no").status_code == 201
    assert "SOB" not in {i["source_text"] for i in _mappings(app_client, document)}
    shown = _named(app_client, document, "SOB", include_rejected="true")
    assert shown["verification_state"] == "rejected"


def test_a_version_or_a_fact_that_does_not_exist_is_not_found(app_client: TestClient) -> None:
    document = _normalized(app_client)
    unknown = "00000000-0000-4000-8000-0000000000ff"
    assert (
        app_client.get(f"{API}/documents/{document['id']}/versions/{unknown}/mappings").status_code
        == 404
    )
    assert app_client.get(f"{API}/facts/{unknown}/mappings").status_code == 404
    bad = mappings(app_client, document, cursor="nonsense")
    assert (bad.status_code, bad.json()["code"]) == (422, "invalid_cursor")


def test_one_facts_mappings_come_with_every_revision(app_client: TestClient) -> None:
    document = _normalized(app_client)
    sob = _named(app_client, document, "SOB")
    response = app_client.get(f"{API}/facts/{sob['fact_id']}/mappings")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    assert [(m["revision_number"], m["source_text"]) for m in response.json()] == [(1, "SOB")]


# --- deciding -----------------------------------------------------------------------------------


def test_a_reviewer_reads_a_mapping_beside_the_words_it_came_from(app_client: TestClient) -> None:
    document = _normalized(app_client)
    sob = _named(app_client, document, "SOB")
    item = _item(app_client, sob["id"])
    assert item["decision_number"] is None
    assert item["prompt"] == {"name": "suggest_concepts", "version": 1}
    assert item["document"]["file_name"] == "note.txt"
    assert item["document"]["subject_label"] == "SYN-0001"
    (evidence,) = item["fact"]["evidence"]  # the quoted words the reviewer compares with
    assert evidence["quote"] == "SOB"
    assert item["fact"]["verification_state"] == "unverified"
    plain = _item(app_client, _named(app_client, document, "metformin")["id"])
    assert plain["prompt"] is None  # no model took part in that one


def test_a_mapping_is_verified_and_the_decision_is_kept(app_client: TestClient) -> None:
    document = _normalized(app_client)
    sob = _named(app_client, document, "SOB")
    response = _decide(app_client, sob, decision="verify")
    assert response.status_code == 201
    assert response.headers["cache-control"] == "private, no-store"
    body = response.json()
    assert body["mapping"]["verification_state"] == "verified"
    assert (body["decision"]["decision_number"], body["decision"]["to_state"]) == (1, "verified")
    assert body["decision"]["reviewer_label"] == "Local user"
    assert _item(app_client, sob["id"])["decision_number"] == 1
    history = app_client.get(f"{API}/mappings/{sob['id']}/history").json()["decisions"]
    assert [d["decision"] for d in history] == ["verify"]


def test_a_rejection_needs_a_reason_and_a_reopening_undoes_it(app_client: TestClient) -> None:
    document = _normalized(app_client)
    sob = _named(app_client, document, "SOB")
    no_reason = _decide(app_client, sob, decision="reject")
    assert (no_reason.status_code, no_reason.json()["code"]) == (422, "decision_reason_required")
    assert _decide(app_client, sob, decision="reject", reason="not that concept").status_code == 201
    reopened = _decide(app_client, sob, decision="reopen")
    assert reopened.json()["mapping"]["verification_state"] == "unverified"
    decisions = app_client.get(f"{API}/mappings/{sob['id']}/history").json()["decisions"]
    assert [(d["decision"], d["reason"]) for d in decisions] == [
        ("reject", "not that concept"),
        ("reopen", None),
    ]


def test_a_mapping_cannot_be_corrected_through_the_api(app_client: TestClient) -> None:
    document = _normalized(app_client)
    sob = _named(app_client, document, "SOB")
    response = _decide(app_client, sob, decision="correct", reason="x")
    assert (response.status_code, response.json()["code"]) == (422, "validation_error")


def test_a_stale_decision_is_refused_and_a_repeat_is_answered(app_client: TestClient) -> None:
    document = _normalized(app_client)
    sob = _named(app_client, document, "SOB")
    assert _decide(app_client, sob, decision="verify").status_code == 201
    repeat = app_client.post(
        f"{API}/mappings/{sob['id']}/decisions",
        json={"decision": "verify", "expected_decision_number": None},
    )
    assert repeat.status_code == 200  # the request that made decision 1, sent again
    stale = app_client.post(
        f"{API}/mappings/{sob['id']}/decisions",
        json={"decision": "reject", "expected_decision_number": None, "reason": "late"},
    )
    assert (stale.status_code, stale.json()["code"]) == (409, "decision_conflict")
    again = _decide(app_client, sob, decision="verify")
    assert (again.status_code, again.json()["code"]) == (409, "invalid_transition")
    assert len(app_client.get(f"{API}/mappings/{sob['id']}/history").json()["decisions"]) == 1


def test_an_unknown_mapping_is_not_found_everywhere(app_client: TestClient) -> None:
    unknown = "00000000-0000-4000-8000-0000000000ff"
    assert app_client.get(f"{API}/review/mappings/{unknown}").status_code == 404
    assert app_client.get(f"{API}/mappings/{unknown}/history").status_code == 404
    decide = app_client.post(f"{API}/mappings/{unknown}/decisions", json={"decision": "verify"})
    assert decide.status_code == 404


def test_deciding_a_mapping_does_not_decide_its_fact(app_client: TestClient) -> None:
    document = _normalized(app_client)
    sob = _named(app_client, document, "SOB")
    assert _decide(app_client, sob, decision="verify").status_code == 201
    fact = app_client.get(f"{API}/facts/{sob['fact_id']}").json()
    assert fact["verification_state"] == "unverified"  # the fact still waits for its own review


# --- the review queue ---------------------------------------------------------------------------


def test_the_queue_lists_the_unverified_mappings_with_what_a_model_suggested_first(
    app_client: TestClient,
) -> None:
    document = _normalized(app_client)
    response = app_client.get(f"{API}/review/mappings", params={"limit": 100})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    items = response.json()["items"]
    assert [i["mapping"]["method"] for i in items] == [
        "ai_suggested",
        "rule",
        "exact",
        "exact",
        "exact",
    ]
    assert items[0]["mapping"]["source_text"] == "SOB"
    assert all(i["decision_number"] is None for i in items)
    assert "fact" not in items[0]  # the list is light; the detail carries the fact
    assert items[0]["prompt"] == {"name": "suggest_concepts", "version": 1}
    filtered = app_client.get(f"{API}/review/mappings", params={"field": "observation_unit"}).json()
    assert [i["mapping"]["source_text"] for i in filtered["items"]] == ["mg/dL"]
    assert document


def test_each_state_is_listed_and_paged(app_client: TestClient) -> None:
    document = _normalized(app_client)
    sob = _named(app_client, document, "SOB")
    assert _decide(app_client, sob, decision="reject", reason="no").status_code == 201
    rejected = app_client.get(f"{API}/review/mappings", params={"state": "rejected"}).json()
    assert [i["mapping"]["source_text"] for i in rejected["items"]] == ["SOB"]
    assert rejected["items"][0]["decision_number"] == 1
    first = app_client.get(f"{API}/review/mappings", params={"limit": 2}).json()
    second = app_client.get(
        f"{API}/review/mappings", params={"limit": 2, "cursor": first["next_cursor"]}
    ).json()
    assert len(first["items"]) == len(second["items"]) == 2
    assert (
        app_client.get(f"{API}/review/mappings", params={"state": "corrected"}).status_code == 422
    )
    assert app_client.get(f"{API}/review/mappings", params={"cursor": "nope"}).status_code == 422


# --- what a reviewer says stays out of logs and errors ------------------------------------------


def test_the_reason_does_not_reach_a_log_or_an_error(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    document = _normalized(app_client)
    sob = _named(app_client, document, "SOB")
    caplog.set_level(logging.DEBUG)
    refusals = [
        _decide(app_client, sob, decision="reopen", reason=REASON),
        _decide(app_client, sob, decision="reject", reason="x" * 1001 + REASON),
        _decide(app_client, sob, decision="correct", reason=REASON),
    ]
    assert [r.status_code for r in refusals] == [409, 422, 422]
    assert _decide(app_client, sob, decision="reject", reason=REASON).status_code == 201
    stale = app_client.post(
        f"{API}/mappings/{sob['id']}/decisions",
        json={"decision": "reject", "expected_decision_number": None, "reason": REASON + "!"},
    )
    assert stale.status_code == 409
    for response in (*refusals, stale):
        assert REASON not in response.text
    messages = " ".join(
        record.getMessage() + " " + str(getattr(record, "fields", "")) for record in caplog.records
    )
    assert REASON not in messages


def test_the_wordings_of_the_note_do_not_reach_a_log(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    document = _normalized(app_client)
    _decide(app_client, _named(app_client, document, "SOB"), decision="verify")
    messages = " ".join(
        record.getMessage() + " " + str(getattr(record, "fields", "")) for record in caplog.records
    )
    for wording in ("high blood pressure", "metformin", "mg/dL", "Glucose", "SOB"):
        assert wording not in messages


# --- the contract -------------------------------------------------------------------------------


def _schemas(client: TestClient) -> dict[str, Any]:
    schemas: dict[str, Any] = client.get("/api/openapi.json").json()["components"]["schemas"]
    return schemas


def test_no_fact_schema_knows_about_mappings_or_decision_numbers(client: TestClient) -> None:
    """ADR-0017 and ADR-0018 D1: a fact's JSON is what it was; mappings are read beside it."""
    schemas = _schemas(client)
    for name in (
        "ConditionFactResponse",
        "ObservationFactResponse",
        "MedicationStatementFactResponse",
    ):
        members = set(schemas[name]["properties"])
        assert not members & {"mapping", "mappings", "concept", "decision_number", "quantity"}, name


def test_a_mapping_has_no_decision_number_but_its_review_item_requires_one(
    client: TestClient,
) -> None:
    schemas = _schemas(client)
    assert "decision_number" not in schemas["MappingResponse"]["properties"]
    item = schemas["MappingReviewItemResponse"]
    assert "decision_number" in item["required"]
    kinds = {option.get("type") for option in item["properties"]["decision_number"]["anyOf"]}
    assert kinds == {"integer", "null"}  # required and nullable, never absent


def test_a_mapping_can_be_verified_rejected_or_reopened_and_nothing_else(
    client: TestClient,
) -> None:
    schemas = _schemas(client)
    decision = schemas["MappingDecisionRequest"]["properties"]["decision"]
    assert decision["enum"] == ["verify", "reject", "reopen"]
    assert schemas["MappingResponse"]["properties"]["verification_state"]["enum"] == [
        "unverified",
        "verified",
        "rejected",
    ]
    assert schemas["MappingResponse"]["properties"]["method"]["enum"] == [
        "exact",
        "rule",
        "ai_suggested",
    ]


def test_the_stage_of_a_run_may_now_be_normalize(client: TestClient) -> None:
    stage = _schemas(client)["ProcessingRunResponse"]["properties"]["stage"]
    assert stage["enum"] == ["parse", "extract", "normalize", "chunk", "embed"]
