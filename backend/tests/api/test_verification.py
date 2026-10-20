"""Human verification through the HTTP API (ADR-0018).

What must hold: a decision is a POST that returns the decision and the fact as it now is; a repeat
of the same request is answered, not applied twice; a stale one is refused; the original of a
corrected fact stays readable; a rejected fact leaves the default lists but not the record; the
review list says why each fact is where it is; and neither the reviewer's words nor the document's
appear in an error or a log.
"""

import json
import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient

from medatlas.extraction.service import extract_stage
from medatlas.platform.logging import JsonFormatter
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
from tests.extraction_support import (
    always,
    medication_proposal,
    observation_proposal,
    proposal,
    reply,
    time_proposal,
)

NOTE = (
    b"SYNTHETIC. The patient has type 2 diabetes mellitus.\n\n"
    b"Haemoglobin 118 g/L was measured on 2024-03-04.\n\n"
    b"Metformin 500 mg orally twice daily was restarted.\n\n"
    b"Possible hypertension was raised."
)
ANSWER = reply(
    proposal("p1", "type 2 diabetes mellitus"),
    proposal("p4", "Possible hypertension", "hypertension", certainty="hedged"),
    observations=(
        observation_proposal(
            "p2",
            "Haemoglobin 118 g/L",
            "Haemoglobin",
            "118",
            unit="g/L",
            time=time_proposal("p2", "2024-03-04"),
        ),
    ),
    medications=(
        medication_proposal(
            "p3",
            "Metformin 500 mg orally twice daily was restarted",
            "Metformin",
            dose="500 mg",
            route="orally",
            frequency="twice daily",
            status="taking",
            status_words="restarted",
        ),
    ),
)
ATTRIBUTES = {
    "polarity": "affirmed",
    "experiencer": "subject",
    "modality": "actual",
    "certainty": "stated",
}


def _extracted(client: TestClient) -> dict[str, Any]:
    document = created_document(client, NOTE, "note.txt")
    assert assign(client, document["id"], create_subject(client)["id"]).status_code == 201
    assert start_parse(client, document).status_code == 202
    assert run_worker(client) == 1
    assert start_extract(client, document).status_code == 202
    stage = extract_stage.make_stage(always(ANSWER, name="replay"), model="recorded-model-1")
    assert run_worker(client, stage) == 1
    return document


def _facts(client: TestClient, document: dict[str, Any], **params: Any) -> list[dict[str, Any]]:
    response = facts(client, document, **params)
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def _fact(client: TestClient, document: dict[str, Any], fact_type: str) -> dict[str, Any]:
    return next(f for f in _facts(client, document) if f["fact_type"] == fact_type)


def _decide(client: TestClient, fact: dict[str, Any], **body: Any) -> Any:
    return client.post(f"{API}/facts/{fact['id']}/decisions", json=body)


def _condition_named(client: TestClient, document: dict[str, Any], text: str) -> dict[str, Any]:
    return next(f for f in _facts(client, document) if f.get("condition_text") == text)


# --- deciding -------------------------------------------------------------------------------------


def test_a_fact_starts_unverified_and_its_review_item_says_it_has_no_decision(
    app_client: TestClient,
) -> None:
    document = _extracted(app_client)
    items = _facts(app_client, document)
    assert len(items) == 4
    assert {f["verification_state"] for f in items} == {"unverified"}
    assert all("decision_number" not in f for f in items)  # a fact says nothing of its decisions
    queue = _review(app_client, state="unverified")["items"]
    assert len(queue) == 4
    assert {(i["fact"]["verification_state"], i["decision_number"]) for i in queue} == {
        ("unverified", None)
    }


def test_verifying_returns_the_decision_and_the_fact_as_it_now_is(app_client: TestClient) -> None:
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "type 2 diabetes mellitus")

    response = _decide(app_client, fact, decision="verify")

    assert response.status_code == 201, response.text
    assert response.headers["cache-control"] == "private, no-store"
    body = response.json()
    assert body["decision"]["decision"] == "verify"
    assert (body["decision"]["from_state"], body["decision"]["to_state"]) == (
        "unverified",
        "verified",
    )
    assert body["decision"]["decision_number"] == 1
    assert body["decision"]["reviewer_label"] == "Local user"
    assert body["fact"]["id"] == fact["id"]
    assert body["fact"]["verification_state"] == "verified"
    assert "decision_number" not in body["fact"]  # ADR-0018 D1: the number is on the review item
    assert body["fact"]["origin"] == "ai_extracted"  # a person verified it; a model still found it
    assert app_client.get(f"{API}/facts/{fact['id']}").json() == body["fact"]
    item = app_client.get(f"{API}/review/facts/{fact['id']}").json()
    assert (item["fact"], item["decision_number"]) == (body["fact"], 1)


def test_the_same_request_sent_again_is_answered_with_200_and_the_same_decision(
    app_client: TestClient,
) -> None:
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "type 2 diabetes mellitus")
    first = _decide(app_client, fact, decision="verify")
    second = _decide(app_client, fact, decision="verify")
    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json()["decision"] == first.json()["decision"]
    history = app_client.get(f"{API}/facts/{fact['id']}/history").json()
    assert len(history["decisions"]) == 1


def test_a_request_made_from_an_old_view_is_refused(app_client: TestClient) -> None:
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "type 2 diabetes mellitus")
    assert _decide(app_client, fact, decision="verify").status_code == 201

    stale = _decide(app_client, fact, decision="reject", reason="No")  # still believes: no decision
    assert stale.status_code == 409
    assert stale.json()["code"] == "decision_conflict"
    assert stale.headers["content-type"].startswith("application/problem+json")
    # Sent with the number it now has, it is a different mistake: verified facts are not rejected.
    wrong_move = _decide(
        app_client, fact, decision="reject", reason="No", expected_decision_number=1
    )
    assert (wrong_move.status_code, wrong_move.json()["code"]) == (409, "invalid_transition")


def test_a_reviewer_reads_the_decision_number_from_the_review_item_and_sends_it_back(
    app_client: TestClient,
) -> None:
    """ADR-0018 D1: the number comes from the review endpoints, never from a fact."""
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "type 2 diabetes mellitus")

    def seen() -> int | None:
        item = app_client.get(f"{API}/review/facts/{fact['id']}").json()
        number: int | None = item["decision_number"]
        return number

    first_view = seen()
    assert first_view is None
    verified = _decide(app_client, fact, decision="verify", expected_decision_number=first_view)
    assert verified.status_code == 201, verified.text

    # The view the reviewer held is old now, and the number it carried is refused.
    assert seen() == 1
    stale = _decide(app_client, fact, decision="reopen", expected_decision_number=first_view)
    assert (stale.status_code, stale.json()["code"]) == (409, "decision_conflict")
    assert app_client.get(f"{API}/facts/{fact['id']}").json()["verification_state"] == "verified"

    # The number read from the review item now is accepted, and the item moves on with it.
    reopened = _decide(app_client, fact, decision="reopen", expected_decision_number=seen())
    assert reopened.status_code == 201, reopened.text
    assert reopened.json()["decision"]["decision_number"] == 2
    assert "decision_number" not in reopened.json()["fact"]
    assert seen() == 2
    listed = {
        i["fact"]["id"]: i["decision_number"]
        for i in _review(app_client, state="unverified")["items"]
    }
    assert listed[fact["id"]] == 2
    assert {i["decision_number"] for i in _review(app_client, state="unverified")["items"]} == {
        None,
        2,
    }


def test_the_state_machine_is_enforced_at_the_api(app_client: TestClient) -> None:
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "type 2 diabetes mellitus")
    refused = _decide(app_client, fact, decision="reopen")
    assert (refused.status_code, refused.json()["code"]) == (409, "invalid_transition")
    assert app_client.get(f"{API}/facts/{fact['id']}").json()["verification_state"] == "unverified"


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"decision": "reject"}, "decision_reason_required"),
        ({"decision": "reject", "reason": "  "}, "decision_reason_required"),
        ({"decision": "correct", "reason": "r"}, "correction_required"),
        ({"decision": "verify", "correction": {}}, "validation_error"),
        ({"decision": "approve"}, "validation_error"),
        ({"decision": "verify", "extra": 1}, "validation_error"),
        ({"decision": "verify", "expected_decision_number": 0}, "validation_error"),
        ({"decision": "verify", "reason": "x" * 1001}, "validation_error"),
    ],
)
def test_a_request_that_cannot_be_a_decision_is_refused_with_422(
    app_client: TestClient, body: dict[str, Any], code: str
) -> None:
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "type 2 diabetes mellitus")
    response = _decide(app_client, fact, **body)
    assert (response.status_code, response.json()["code"]) == (422, code)
    assert app_client.get(f"{API}/facts/{fact['id']}").json()["verification_state"] == "unverified"


def test_an_unknown_fact_cannot_be_decided_or_looked_up(app_client: TestClient) -> None:
    missing = "5f0d1c64-0a35-4f1c-9a8e-2f6b1c7d9e10"
    response = app_client.post(f"{API}/facts/{missing}/decisions", json={"decision": "verify"})
    assert (response.status_code, response.json()["code"]) == (404, "fact_not_found")
    assert app_client.get(f"{API}/facts/{missing}/history").status_code == 404


def test_a_fact_cannot_be_edited_or_deleted_only_decided(app_client: TestClient) -> None:
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "type 2 diabetes mellitus")
    for method in ("put", "patch", "delete"):
        response = getattr(app_client, method)(f"{API}/facts/{fact['id']}")
        assert response.status_code in {404, 405}, method
    assert app_client.get(f"{API}/facts/{fact['id']}").json()["verification_state"] == "unverified"


# --- corrections ----------------------------------------------------------------------------------


def test_a_correction_is_a_second_revision_and_the_history_keeps_the_original(
    app_client: TestClient,
) -> None:
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "type 2 diabetes mellitus")
    correction = {
        "fact_type": "condition",
        "condition_text": "type 2 diabetes mellitus, newly diagnosed",
        **ATTRIBUTES,
        "certainty": "hedged",
    }

    response = _decide(
        app_client,
        fact,
        decision="correct",
        reason="The note says it is new",
        correction=correction,
    )

    assert response.status_code == 201, response.text
    after = response.json()["fact"]
    assert (after["verification_state"], after["revision_number"]) == ("corrected", 2)
    assert after["condition_text"] == "type 2 diabetes mellitus, newly diagnosed"
    assert after["certainty"] == "hedged"
    assert after["evidence"] == fact["evidence"]  # the passage it points to is unchanged
    assert response.json()["decision"]["revision_number"] == 2

    history = app_client.get(f"{API}/facts/{fact['id']}/history").json()
    original, corrected = history["revisions"]
    assert (original["revision_number"], original["written_by"]) == (1, "extraction")
    assert original["content"]["condition_text"] == "type 2 diabetes mellitus"
    assert original["run_id"] == fact["producer"]["run_id"]
    assert (corrected["revision_number"], corrected["written_by"]) == (2, "reviewer")
    assert corrected["content"]["condition_text"] == "type 2 diabetes mellitus, newly diagnosed"
    assert corrected["reviewer_id"] == response.json()["decision"]["reviewer_id"]
    assert [d["decision"] for d in history["decisions"]] == ["correct"]
    assert history["decisions"][0]["reason"] == "The note says it is new"
    assert app_client.headers.get("cache-control") is None  # a request header, not the response
    assert app_client.get(f"{API}/facts/{fact['id']}/history").headers["cache-control"] == (
        "private, no-store"
    )


def test_a_corrected_observation_keeps_the_time_it_had(app_client: TestClient) -> None:
    document = _extracted(app_client)
    fact = _fact(app_client, document, "observation")
    correction = {
        "fact_type": "observation",
        "name": "Haemoglobin",
        "value_text": "119",
        "unit": "g/L",
        "reference_range": "",
        "flag": None,
        **ATTRIBUTES,
    }
    response = _decide(
        app_client, fact, decision="correct", reason="Misread", correction=correction
    )
    after = response.json()["fact"]
    assert (after["value_text"], after["value_numeric"], after["reference_range"]) == (
        "119",
        "119",
        None,  # a blank optional text is no text
    )
    assert after["temporal"] == fact["temporal"]  # the time of revision 1, carried forward
    assert after["temporal"]["basis"] == "stated_date"


def test_a_correction_that_changes_nothing_is_refused(app_client: TestClient) -> None:
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "type 2 diabetes mellitus")
    same = {"fact_type": "condition", "condition_text": "type 2 diabetes mellitus", **ATTRIBUTES}
    response = _decide(app_client, fact, decision="correct", reason="r", correction=same)
    assert (response.status_code, response.json()["code"]) == (422, "correction_unchanged")
    assert len(app_client.get(f"{API}/facts/{fact['id']}/history").json()["revisions"]) == 1


def test_a_correction_for_another_kind_of_fact_is_refused(app_client: TestClient) -> None:
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "type 2 diabetes mellitus")
    other = {"fact_type": "observation", "name": "x", "value_text": "1", **ATTRIBUTES}
    response = _decide(app_client, fact, decision="correct", reason="r", correction=other)
    assert (response.status_code, response.json()["code"]) == (422, "correction_type_mismatch")
    assert len(app_client.get(f"{API}/facts/{fact['id']}/history").json()["revisions"]) == 1


@pytest.mark.parametrize(
    "bad",
    [
        {"condition_text": ""},
        {"condition_text": "x" * 501},
        {"condition_text": "a\u0000b"},
        {"polarity": "maybe"},
        {"surprise": True},
    ],
)
def test_content_the_database_could_not_hold_is_refused_at_the_boundary(
    app_client: TestClient, bad: dict[str, Any]
) -> None:
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "type 2 diabetes mellitus")
    correction = {"fact_type": "condition", "condition_text": "ok", **ATTRIBUTES, **bad}
    response = _decide(app_client, fact, decision="correct", reason="r", correction=correction)
    assert (response.status_code, response.json()["code"]) == (422, "validation_error")


# --- what a default view shows --------------------------------------------------------------------


def test_a_rejected_fact_leaves_the_default_list_and_comes_back_when_asked_for(
    app_client: TestClient,
) -> None:
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "hypertension")
    assert _decide(app_client, fact, decision="reject", reason="A question").status_code == 201

    assert fact["id"] not in {f["id"] for f in _facts(app_client, document)}
    assert len(_facts(app_client, document)) == 3
    with_rejected = _facts(app_client, document, include_rejected="true")
    assert fact["id"] in {f["id"] for f in with_rejected}
    rejected = next(f for f in with_rejected if f["id"] == fact["id"])
    assert rejected["verification_state"] == "rejected"
    one = app_client.get(f"{API}/facts/{fact['id']}")  # by id: always
    assert (one.status_code, one.json()["verification_state"]) == (200, "rejected")

    assert (
        _decide(app_client, fact, decision="reopen", expected_decision_number=1).status_code == 201
    )
    assert fact["id"] in {f["id"] for f in _facts(app_client, document)}


# --- the review list ------------------------------------------------------------------------------


def _review(client: TestClient, **params: Any) -> dict[str, Any]:
    response = client.get(f"{API}/review/facts", params=params)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "private, no-store"
    body: dict[str, Any] = response.json()
    return body


def test_the_queue_puts_what_the_document_is_unsure_of_first_and_says_why(
    app_client: TestClient,
) -> None:
    document = _extracted(app_client)
    queue = _review(app_client)
    names = [
        item["fact"].get("condition_text") or item["fact"].get("name") or item["fact"]["substance"]
        for item in queue["items"]
    ]
    assert names[0] == "hypertension"
    assert queue["items"][0]["reasons"] == ["certainty_hedged"]
    assert all(item["reasons"] == [] for item in queue["items"][1:])
    first = queue["items"][0]
    assert first["document"]["document_id"] == document["id"]
    assert first["document"]["version_id"] == document["latest_version"]["id"]
    assert first["document"]["file_name"] == "note.txt"
    assert first["document"]["subject_label"] == "SYN-0001"
    assert first["fact"]["verification_state"] == "unverified"
    assert first["fact"]["evidence"]


def test_a_review_item_names_the_prompt_and_nothing_else_about_it(app_client: TestClient) -> None:
    """Prompt name and version for the reviewer; never its text, its hash, or the model's input."""
    document = _extracted(app_client)
    queue = _review(app_client)
    assert queue["items"]
    for item in queue["items"]:
        assert item["prompt"] == {"name": "extract_facts", "version": 1}
    fact = _condition_named(app_client, document, "hypertension")
    single = app_client.get(f"{API}/review/facts/{fact['id']}").json()
    assert single["prompt"] == {"name": "extract_facts", "version": 1}
    # Distinct from how the fact says it was found: the model and provider are on its producer.
    assert single["fact"]["producer"]["model"] == "recorded-model-1"
    assert "model" not in single["prompt"]
    assert "provider" not in single["prompt"]


def test_a_fact_itself_still_has_no_prompt_member(app_client: TestClient) -> None:
    """The prompt is on the review item only: a fact's own JSON is unchanged (ADR-0017's shape)."""
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "hypertension")
    assert "prompt" not in fact
    assert "prompt" not in fact["producer"]
    by_id = app_client.get(f"{API}/facts/{fact['id']}").json()
    assert "prompt" not in by_id
    assert "prompt" not in by_id["producer"]
    contract = app_client.app.openapi()["components"]["schemas"]  # type: ignore[attr-defined]
    for name in (
        "ConditionFactResponse",
        "ObservationFactResponse",
        "MedicationStatementFactResponse",
    ):
        assert "prompt" not in contract[name]["properties"]
    assert "prompt" in contract["ReviewItemResponse"]["required"]
    assert set(contract["ReviewPromptResponse"]["properties"]) == {"name", "version"}


def test_the_decision_number_is_required_on_the_review_item_and_is_on_no_fact(
    app_client: TestClient,
) -> None:
    """ADR-0018 D1: the review item always carries the number (null if none); a fact never does."""
    document = _extracted(app_client)
    contract = app_client.app.openapi()["components"]["schemas"]  # type: ignore[attr-defined]
    item_schema = contract["ReviewItemResponse"]
    assert "decision_number" in item_schema["required"]
    assert {"type": "integer"} in item_schema["properties"]["decision_number"]["anyOf"]
    assert {"type": "null"} in item_schema["properties"]["decision_number"]["anyOf"]
    for name in (
        "ConditionFactResponse",
        "ObservationFactResponse",
        "MedicationStatementFactResponse",
    ):
        assert "decision_number" not in contract[name]["properties"], name
    # The same on the wire, in every state: a decided and a rejected fact included.
    fact = _condition_named(app_client, document, "hypertension")
    assert _decide(app_client, fact, decision="reject", reason="A question").status_code == 201
    for state in ("unverified", "rejected"):
        for item in _review(app_client, state=state)["items"]:
            assert "decision_number" in item
            assert "decision_number" not in item["fact"]
    rejected = _review(app_client, state="rejected")["items"]
    assert [i["decision_number"] for i in rejected] == [1]
    for listed in _facts(app_client, document, include_rejected="true"):
        assert "decision_number" not in listed


def test_the_queue_pages_without_skipping_or_repeating_and_other_states_are_listed(
    app_client: TestClient,
) -> None:
    document = _extracted(app_client)
    seen: list[str] = []
    page = _review(app_client, limit=2)
    while True:
        seen.extend(item["fact"]["id"] for item in page["items"])
        if page["next_cursor"] is None:
            break
        _decide(app_client, page["items"][0]["fact"], decision="verify")  # decided meanwhile
        page = _review(app_client, limit=2, cursor=page["next_cursor"])
    assert len(seen) == 4
    assert len(set(seen)) == 4
    assert _review(app_client)["items"] != []  # the undecided ones are still queued
    verified = _review(app_client, state="verified")
    assert [i["fact"]["verification_state"] for i in verified["items"]] == ["verified"]
    assert _review(app_client, state="rejected")["items"] == []
    assert _review(app_client, fact_type="observation")["items"][0]["fact"]["name"] == "Haemoglobin"
    assert document


@pytest.mark.parametrize(
    "params",
    [{"state": "approved"}, {"fact_type": "procedure"}, {"limit": 0}, {"limit": 101}],
)
def test_a_review_request_with_a_value_we_do_not_have_is_refused(
    app_client: TestClient, params: dict[str, Any]
) -> None:
    response = app_client.get(f"{API}/review/facts", params=params)
    assert (response.status_code, response.json()["code"]) == (422, "validation_error")


def test_a_cursor_that_is_not_ours_is_refused(app_client: TestClient) -> None:
    response = app_client.get(f"{API}/review/facts", params={"cursor": "not-a-cursor"})
    assert (response.status_code, response.json()["code"]) == (422, "invalid_cursor")


# --- the reviewer's words stay out of errors and logs --------------------------------------------

REASON = "SENTINEL-REASON-7f3a"
WORDS = "SENTINEL-CORRECTED-WORDS-91c2"


def test_rejecting_every_fact_does_not_free_the_document_for_reassignment(
    app_client: TestClient,
) -> None:
    """A rejected fact is still derived data (DATA-MODEL 3.2a: a fact in any state counts)."""
    document = _extracted(app_client)
    other = create_subject(app_client, "SYN-0003")
    for fact in _facts(app_client, document):
        assert _decide(app_client, fact, decision="reject", reason="No").status_code == 201
    assert _facts(app_client, document) == []  # the default view is empty

    response = assign(app_client, document["id"], other["id"], action="reassign", reason="Oops")
    assert (response.status_code, response.json()["code"]) == (409, "document_has_derived_data")


def test_neither_the_reason_nor_the_corrected_words_reach_a_log_or_an_error(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "type 2 diabetes mellitus")
    caplog.set_level(logging.DEBUG)
    correction = {"fact_type": "condition", "condition_text": WORDS, **ATTRIBUTES}
    refusals = [
        _decide(app_client, fact, decision="correct", reason=REASON, correction={"bad": WORDS}),
        _decide(app_client, fact, decision="correct", reason=REASON),
        _decide(app_client, fact, decision="reopen", reason=REASON),
        _decide(
            app_client,
            fact,
            decision="correct",
            reason="x" * 1001 + REASON,
            correction=correction,
        ),
    ]
    assert [r.status_code for r in refusals] == [422, 422, 409, 422]
    ok = _decide(app_client, fact, decision="correct", reason=REASON, correction=correction)
    assert ok.status_code == 201
    stale = _decide(
        app_client, fact, decision="correct", reason=REASON, correction=correction
    )  # a repeat is fine; an altered one is a conflict
    assert stale.status_code == 200
    conflict = _decide(
        app_client,
        fact,
        decision="correct",
        reason=REASON + "!",
        correction=correction,
    )
    assert conflict.status_code == 409

    for response in (*refusals, conflict):
        assert REASON not in response.text
        assert WORDS not in response.text
    rendered = "\n".join(
        JsonFormatter().format(record)
        for record in caplog.records
        if record.name.startswith("medatlas")
    )
    assert "request completed" in rendered
    assert REASON not in rendered
    assert WORDS not in rendered
    for line in rendered.splitlines():
        assert json.loads(line)  # every line is structured, as elsewhere


def test_one_fact_can_be_opened_for_review_in_any_state_with_its_document(
    app_client: TestClient,
) -> None:
    document = _extracted(app_client)
    fact = _condition_named(app_client, document, "hypertension")
    _decide(app_client, fact, decision="reject", reason="A question")
    response = app_client.get(f"{API}/review/facts/{fact['id']}")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    item = response.json()
    assert item["fact"]["id"] == fact["id"]
    assert item["fact"]["verification_state"] == "rejected"
    assert item["reasons"] == ["certainty_hedged"]
    assert item["document"]["file_name"] == "note.txt"
    assert item["document"]["document_id"] == document["id"]
    missing = app_client.get(f"{API}/review/facts/5f0d1c64-0a35-4f1c-9a8e-2f6b1c7d9e10")
    assert (missing.status_code, missing.json()["code"]) == (404, "fact_not_found")
