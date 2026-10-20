"""The M6 review journey, end to end, through the real API, worker, and database.

The roadmap asks for "an end-to-end review journey". There is no browser tooling in this repository,
so this is the part of that journey that does not need a browser, run exactly as a reviewer's
session would reach it: a document is uploaded, given a subject, parsed and extracted by the worker
(with the offline replay stage), reviewed, corrected, rejected, reopened, raced by someone else, and
exported. Along the way it holds the properties the real-browser walkthrough of 2026-10-16 checked
at the API: nothing is decided by looking, a decision is recorded with its reason and reviewer, the
original and the evidence and the time survive a correction, a stale decision is refused, and
nothing a reviewer does changes what the model proposed or where it pointed.

What it cannot show (layout, focus, keyboard, a narrow window, Thai, dark mode) is covered by the
web tests where jsdom can see it, and otherwise by the manual browser check recorded in the M6
report. Those are not claimed to be reproducible from this file.
"""

from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from medatlas.extraction.service import extract_stage
from medatlas.verification.service import feedback_service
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
from tests.api.test_verification import ANSWER, ATTRIBUTES, NOTE
from tests.extraction_support import always

STATES = ("unverified", "verified", "corrected", "rejected")


def _review(client: TestClient, state: str) -> list[dict[str, Any]]:
    response = client.get(f"{API}/review/facts", params={"state": state, "limit": 100})
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def _counts(client: TestClient) -> dict[str, int]:
    return {state: len(_review(client, state)) for state in STATES}


def _named(client: TestClient, document: dict[str, Any], name: str) -> dict[str, Any]:
    """A fact of the document by its stated words, whatever its state."""
    items: list[dict[str, Any]] = facts(client, document, include_rejected=True).json()["items"]
    for fact in items:
        if name in (fact.get("condition_text"), fact.get("name"), fact.get("substance")):
            return fact
    raise AssertionError(f"no fact named {name!r}")


def _get(client: TestClient, fact_id: str) -> dict[str, Any]:
    response = client.get(f"{API}/facts/{fact_id}")
    assert response.status_code == 200, response.text
    fact: dict[str, Any] = response.json()
    return fact


def _review_item(client: TestClient, fact_id: str) -> dict[str, Any]:
    response = client.get(f"{API}/review/facts/{fact_id}")
    assert response.status_code == 200, response.text
    item: dict[str, Any] = response.json()
    return item


def _decide(client: TestClient, fact: dict[str, Any], **body: Any) -> Any:
    """A decision made as the page makes it: naming the decision number the review item showed."""
    body.setdefault("expected_decision_number", _review_item(client, fact["id"])["decision_number"])
    return client.post(f"{API}/facts/{fact['id']}/decisions", json=body)


def _history(client: TestClient, fact: dict[str, Any]) -> dict[str, Any]:
    response = client.get(f"{API}/facts/{fact['id']}/history")
    assert response.status_code == 200, response.text
    history: dict[str, Any] = response.json()
    return history


def test_a_reviewer_takes_a_note_from_upload_to_a_labelled_export(app_client: TestClient) -> None:
    app: FastAPI = app_client.app  # type: ignore[assignment]

    # --- upload, subject, parse, extract: the worker does the work, no model is called ------------
    document = created_document(app_client, NOTE, "note.txt")
    refused = start_extract(app_client, document)
    assert (refused.status_code, refused.json()["code"]) == (409, "subject_required")
    assert assign(app_client, document["id"], create_subject(app_client)["id"]).status_code == 201
    assert start_parse(app_client, document).status_code == 202
    assert run_worker(app_client) == 1
    assert start_extract(app_client, document).status_code == 202
    stage = extract_stage.make_stage(always(ANSWER, name="replay"), model="recorded-model-1")
    assert run_worker(app_client, stage) == 1

    # --- what the model proposed: all unverified, all AI-extracted, none decided ----------------
    proposed = facts(app_client, document).json()["items"]
    assert len(proposed) == 4
    for fact in proposed:
        assert (fact["origin"], fact["verification_state"]) == ("ai_extracted", "unverified")
        assert "decision_number" not in fact  # ADR-0018 D1: a fact never carries it
        assert _review_item(app_client, fact["id"])["decision_number"] is None
    assert _counts(app_client) == {"unverified": 4, "verified": 0, "corrected": 0, "rejected": 0}
    evidence_before = {fact["id"]: fact["evidence"] for fact in proposed}

    # --- the queue: the unsure fact first, with why, the document, and the prompt ----------------
    queue = _review(app_client, "unverified")
    assert queue[0]["fact"].get("condition_text") == "hypertension"
    assert queue[0]["reasons"] == ["certainty_hedged"]
    for item in queue:
        assert item["document"]["file_name"] == "note.txt"
        assert item["document"]["subject_label"] == "SYN-0001"
        assert item["prompt"] == {"name": "extract_facts", "version": 1}
    diabetes = _named(app_client, document, "type 2 diabetes mellitus")
    hypertension = _named(app_client, document, "hypertension")
    haemoglobin = _named(app_client, document, "Haemoglobin")
    metformin = _named(app_client, document, "Metformin")
    time_before = haemoglobin["temporal"]

    # --- verify, then undo: both decisions stay in the history ------------------------------------
    verified = _decide(app_client, diabetes, decision="verify")
    assert verified.status_code == 201
    assert verified.json()["fact"]["verification_state"] == "verified"
    assert _counts(app_client)["verified"] == 1
    reopened = _decide(app_client, diabetes, decision="reopen")
    assert reopened.status_code == 201
    assert reopened.json()["fact"]["verification_state"] == "unverified"
    decisions = _history(app_client, diabetes)["decisions"]
    assert [d["decision"] for d in decisions] == ["verify", "reopen"]
    assert {d["reviewer_label"] for d in decisions} == {"Local user"}

    # --- reject needs a reason; the default view omits a rejected fact, the record keeps it -----
    no_reason = _decide(app_client, hypertension, decision="reject")
    assert (no_reason.status_code, no_reason.json()["code"]) == (422, "decision_reason_required")
    assert _get(app_client, hypertension["id"])["verification_state"] == "unverified"
    rejected = _decide(app_client, hypertension, decision="reject", reason="Only a possibility")
    assert rejected.status_code == 201
    default_view = {f["id"] for f in facts(app_client, document).json()["items"]}
    assert hypertension["id"] not in default_view
    with_rejected = facts(app_client, document, include_rejected=True).json()["items"]
    assert hypertension["id"] in {f["id"] for f in with_rejected}
    assert [i["fact"]["id"] for i in _review(app_client, "rejected")] == [hypertension["id"]]
    assert _decide(app_client, hypertension, decision="reopen").status_code == 201
    assert hypertension["id"] in {f["id"] for f in facts(app_client, document).json()["items"]}

    # --- correct: a new revision, the original kept, the time and the evidence untouched ----------
    correction = {
        "fact_type": "observation",
        "name": "Haemoglobin",
        "value_text": "119",
        "unit": "g/L",
        **ATTRIBUTES,
    }
    corrected = _decide(
        app_client, haemoglobin, decision="correct", reason="Misread", correction=correction
    )
    assert corrected.status_code == 201, corrected.text
    after = corrected.json()["fact"]
    assert (after["verification_state"], after["revision_number"]) == ("corrected", 2)
    assert after["value_text"] == "119"
    assert after["origin"] == "ai_extracted"  # a correction never makes a fact something else
    assert after["temporal"] == time_before
    assert after["evidence"] == haemoglobin["evidence"]
    revisions = _history(app_client, haemoglobin)["revisions"]
    assert [(r["revision_number"], r["written_by"]) for r in revisions] == [
        (1, "extraction"),
        (2, "reviewer"),
    ]
    assert revisions[0]["content"]["value_text"] == "118"
    assert revisions[1]["content"]["value_text"] == "119"

    # --- a decision made elsewhere meanwhile: the stale one is refused and overwrites nothing -----
    elsewhere = _decide(app_client, metformin, decision="reject", reason="Decided elsewhere")
    assert elsewhere.status_code == 201
    assert _review_item(app_client, metformin["id"])["decision_number"] == 1
    stale = app_client.post(
        f"{API}/facts/{metformin['id']}/decisions",
        json={"decision": "verify", "expected_decision_number": None},
    )
    assert (stale.status_code, stale.json()["code"]) == (409, "decision_conflict")
    assert _get(app_client, metformin["id"])["verification_state"] == "rejected"
    assert len(_history(app_client, metformin)["decisions"]) == 1
    assert "Decided elsewhere" not in stale.text  # an error carries no reviewer's words

    # --- nothing a reviewer did changed what the model pointed at or what it said it was --------
    for fact in facts(app_client, document, include_rejected=True).json()["items"]:
        assert fact["evidence"] == evidence_before[fact["id"]]
        assert fact["origin"] == "ai_extracted"
    assert _counts(app_client) == {"unverified": 2, "verified": 0, "corrected": 1, "rejected": 1}

    # --- the export: only what a person settled, with the label, the reason, and the prompt -------
    export = feedback_service.build(app.state.db)
    assert export["synthetic"] is True
    assert export["case_count"] == 2
    cases = {case["label"]: case for case in export["cases"]}
    assert set(cases) == {"corrected", "rejected"}  # the reopened facts have lost their labels
    assert cases["corrected"]["original"]["value_text"] == "118"
    assert cases["corrected"]["final"]["value_text"] == "119"
    assert cases["rejected"]["decisions"][-1]["reason"] == "Decided elsewhere"
    for case in cases.values():
        assert case["extracted_by"]["prompt"] == {"name": "extract_facts", "version": 1}
        assert case["extracted_by"]["model"] == "recorded-model-1"
