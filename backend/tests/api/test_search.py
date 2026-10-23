"""The search API (M11, ADR-0024): words found inside one subject, and why.

What must hold: a version is prepared for search by an explicit request that needs a subject and a
parse; a search is always inside the subject named in its path and never returns another subject's
passages or facts; every passage says exactly where it is (segment, offsets, version) and marks the
words that matched as ranges, never markup; a fact comes back as the fact endpoints return it, with
its state, certainty, and whether it is affirmed or negated; rejected facts appear only when asked
for; a phrase is only ever data and is never echoed in an error or written to a log; and an
evaluation subject can be searched by naming it.
"""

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
    run_worker,
    search,
    segments,
    start_chunk,
    start_extract,
    start_parse,
)
from tests.extraction_support import (
    always,
    event_proposal,
    medication_proposal,
    observation_proposal,
    procedure_proposal,
    proposal,
    reply,
    time_proposal,
)

RECORDED_MODEL = "recorded-model-1"
NOTE = (
    "Admitted: 2024-03-04.\n\n"
    "Patient has hypertension. No chest pain today. Mother had diabetes.\n\n"
    "Glucose 11.2 mmol/L. Metformin 500 mg daily since 2019.\n\n"
    "Appendectomy in 1989."
)
ANSWER = reply(
    proposal("p2", "Patient has hypertension", "hypertension"),
    proposal("p2", "No chest pain today", "chest pain", polarity="negated"),
    proposal("p2", "Mother had diabetes", "diabetes", experiencer="family_member"),
    observations=(observation_proposal("p3", "Glucose 11.2 mmol/L", "Glucose", "11.2"),),
    medications=(
        medication_proposal(
            "p3",
            "Metformin 500 mg daily",
            "Metformin",
            dose="500 mg",
            frequency="daily",
            time=time_proposal("p3", "2019"),
        ),
    ),
    procedures=(
        procedure_proposal(
            "p4",
            "Appendectomy in 1989",
            "Appendectomy",
            modality="historical",
            time=time_proposal("p4", "in 1989"),
        ),
    ),
    events=(
        event_proposal(
            "p1", "Admitted: 2024-03-04", "Admitted", time=time_proposal("p1", "2024-03-04")
        ),
    ),
)


def _prepared(
    client: TestClient, label: str = "SYN-0001", note: bytes = NOTE.encode(), extract: bool = True
) -> tuple[dict[str, Any], str]:
    """A subject with one document: assigned, parsed, extracted (if asked), and chunked."""
    subject = create_subject(client, label)
    document = created_document(client, note, "note.txt", document_type="note")
    assert assign(client, document["id"], subject["id"]).status_code == 201
    assert start_parse(client, document).status_code == 202
    assert run_worker(client) == 1
    if extract:
        assert start_extract(client, document).status_code == 202
        stage = extract_stage.make_stage(always(ANSWER, name="replay"), model=RECORDED_MODEL)
        assert run_worker(client, stage) == 1
    assert start_chunk(client, document).status_code == 202
    assert run_worker(client) == 1
    return document, subject["id"]


def _found(client: TestClient, subject_id: str, q: str, **params: Any) -> dict[str, Any]:
    response = search(client, subject_id, q, **params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _fact_names(body: dict[str, Any]) -> set[str]:
    names = set()
    for hit in body["facts"]["items"]:
        fact = hit["fact"]
        for key in ("condition_text", "name", "substance", "procedure_text", "event_text"):
            if key in fact:
                names.add(fact[key])
    return names


# --- preparing a version for search -------------------------------------------------------------


def test_a_parsed_version_is_chunked_by_an_explicit_request(app_client: TestClient) -> None:
    subject = create_subject(app_client)
    document = created_document(app_client, NOTE.encode())
    assert assign(app_client, document["id"], subject["id"]).status_code == 201
    assert start_parse(app_client, document).status_code == 202
    run_worker(app_client)
    queued = start_chunk(app_client, document)
    assert queued.status_code == 202
    run = queued.json()
    assert (run["stage"], run["status"], run["provider"], run["model"]) == (
        "chunk",
        "queued",
        None,
        None,
    )
    assert run["component_name"] == "chunk_text"
    assert start_chunk(app_client, document).json()["id"] == run["id"]  # asking again: same run
    assert run_worker(app_client) == 1
    done = start_chunk(app_client, document)
    assert (done.status_code, done.json()["status"], done.json()["id"]) == (
        200,
        "succeeded",
        run["id"],
    )


def test_nothing_is_chunked_without_a_subject_or_a_parse(app_client: TestClient) -> None:
    document = created_document(app_client, NOTE.encode())  # unassigned and unparsed
    assert start_chunk(app_client, document).json()["code"] == "subject_required"
    subject = create_subject(app_client)
    assert assign(app_client, document["id"], subject["id"]).status_code == 201
    refused = start_chunk(app_client, document)
    assert (refused.status_code, refused.json()["code"]) == (409, "parse_required")


def test_chunking_an_unknown_version_is_not_found(app_client: TestClient) -> None:
    document = created_document(app_client, NOTE.encode())
    unknown = "00000000-0000-0000-0000-000000000000"
    response = app_client.post(f"{API}/documents/{document['id']}/versions/{unknown}/chunk")
    assert (response.status_code, response.json()["code"]) == (404, "document_version_not_found")


def test_a_chunked_document_can_no_longer_be_reassigned(app_client: TestClient) -> None:
    document, _ = _prepared(app_client, extract=False)
    other = create_subject(app_client, "SYN-0002")
    response = assign(app_client, document["id"], other["id"], "reassign", reason="Wrong subject")
    assert (response.status_code, response.json()["code"]) == (409, "document_has_chunks")


# --- a passage ----------------------------------------------------------------------------------


def test_a_passage_says_exactly_where_it_is_and_marks_the_words_that_matched(
    app_client: TestClient,
) -> None:
    document, subject = _prepared(app_client, extract=False)
    body = _found(app_client, subject, "Chest PAIN")
    assert body["subject_id"] == subject
    assert (body["passages"]["total"], body["passages"]["truncated"]) == (1, False)
    hit = body["passages"]["items"][0]
    assert (hit["method"], hit["text"]) == (
        "keyword",
        "Patient has hypertension. No chest pain today. Mother had diabetes.",
    )
    assert [hit["text"][h["start"] : h["end"]] for h in hit["highlights"]] == ["chest", "pain"]
    assert hit["matched_terms"] == ["chest", "pain"]
    assert hit["score"] > 0
    assert hit["document"]["document_id"] == document["id"]
    assert hit["document"]["version_id"] == document["latest_version"]["id"]
    assert (hit["document"]["version_number"], hit["document"]["file_name"]) == (1, "note.txt")


def test_a_passage_maps_back_to_the_segment_it_was_cut_from(app_client: TestClient) -> None:
    document, subject = _prepared(app_client, extract=False)
    hit = _found(app_client, subject, "glucose")["passages"]["items"][0]
    listed = segments(app_client, document).json()["items"]
    segment = next(s for s in listed if s["id"] == hit["segment_id"])
    assert segment["path"] == hit["segment_path"] == "p3"
    assert segment["text"][hit["start_offset"] : hit["end_offset"]] == hit["text"]


def test_a_document_is_found_only_once_it_is_chunked(app_client: TestClient) -> None:
    subject = create_subject(app_client)
    document = created_document(app_client, NOTE.encode())
    assert assign(app_client, document["id"], subject["id"]).status_code == 201
    assert start_parse(app_client, document).status_code == 202
    run_worker(app_client)
    assert _found(app_client, subject["id"], "hypertension")["passages"]["total"] == 0
    assert start_chunk(app_client, document).status_code == 202
    run_worker(app_client)
    assert _found(app_client, subject["id"], "hypertension")["passages"]["total"] == 1


# --- a fact -------------------------------------------------------------------------------------


def test_a_fact_comes_back_as_the_fact_endpoints_return_it(app_client: TestClient) -> None:
    _, subject = _prepared(app_client)
    body = _found(app_client, subject, "metformin")
    (hit,) = body["facts"]["items"]
    fact = hit["fact"]
    assert fact["fact_type"] == "medication_statement"
    assert fact["substance"] == "Metformin"
    assert (fact["origin"], fact["verification_state"], fact["certainty"]) == (
        "ai_extracted",
        "unverified",
        "stated",
    )
    assert fact["evidence"], "a fact is never returned without the words it came from"
    assert hit["method"] == "keyword"
    assert hit["score"] > 0
    assert [m["field"] for m in hit["matched_fields"]] == ["substance"]
    assert hit["matched_terms"] == ["metformin"]
    assert hit["document"]["file_name"] == "note.txt"


def test_a_negated_or_family_fact_is_returned_as_what_it_says(app_client: TestClient) -> None:
    _, subject = _prepared(app_client)
    by_name = {
        hit["fact"]["condition_text"]: hit["fact"]
        for hit in _found(app_client, subject, "chest pain or diabetes")["facts"]["items"]
    }
    assert by_name["chest pain"]["polarity"] == "negated"
    assert by_name["diabetes"]["experiencer"] == "family_member"
    # a match says the words are there, not that the subject has the thing
    assert by_name["chest pain"]["certainty"] == "stated"


def test_every_kind_of_fact_is_found_by_its_words(app_client: TestClient) -> None:
    _, subject = _prepared(app_client)
    assert _fact_names(_found(app_client, subject, "hypertension")) == {"hypertension"}
    assert _fact_names(_found(app_client, subject, "glucose")) == {"Glucose"}
    assert _fact_names(_found(app_client, subject, "500 mg")) == {"Metformin"}
    assert _fact_names(_found(app_client, subject, "appendectomy")) == {"Appendectomy"}
    assert _fact_names(_found(app_client, subject, "admitted")) == {"Admitted"}


def test_the_time_a_fact_states_is_not_a_word_that_finds_it(app_client: TestClient) -> None:
    _, subject = _prepared(app_client)
    body = _found(app_client, subject, "1989")
    assert body["facts"]["total"] == 0
    assert body["passages"]["total"] == 1  # but the document says it


def test_a_rejected_fact_appears_only_when_the_search_names_rejected(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client)
    (hit,) = _found(app_client, subject, "hypertension")["facts"]["items"]
    decision = app_client.post(
        f"{API}/facts/{hit['fact']['id']}/decisions",
        json={
            "decision": "reject",
            "reason": "Not what the note says",
            "expected_decision_number": None,
        },
    )
    assert decision.status_code == 201, decision.text
    assert _found(app_client, subject, "hypertension")["facts"]["total"] == 0
    shown = _found(app_client, subject, "hypertension", verification_state="rejected")
    assert [h["fact"]["verification_state"] for h in shown["facts"]["items"]] == ["rejected"]
    every = _found(
        app_client, subject, "hypertension", verification_state=["unverified", "rejected"]
    )
    assert every["facts"]["total"] == 1
    assert _found(app_client, subject, "hypertension")["passages"]["total"] == 1  # the document


# --- filters and size ---------------------------------------------------------------------------


def test_filters_narrow_the_search(app_client: TestClient) -> None:
    _, subject = _prepared(app_client)
    kept = _found(app_client, subject, "hypertension", document_type="note")
    assert (kept["passages"]["total"], kept["facts"]["total"]) == (1, 1)
    dropped = _found(app_client, subject, "hypertension", document_type="letter")
    assert (dropped["passages"]["total"], dropped["facts"]["total"]) == (0, 0)
    before = _found(app_client, subject, "appendectomy or metformin", date_to="1990-12-31")
    assert _fact_names(before) == {"Appendectomy"}
    after = _found(app_client, subject, "appendectomy or metformin", date_from="2019-01-01")
    assert _fact_names(after) == {"Metformin"}


def test_a_date_range_never_removes_a_fact_that_has_no_date(app_client: TestClient) -> None:
    _, subject = _prepared(app_client)
    body = _found(app_client, subject, "hypertension", date_from="2030-01-01")
    assert body["facts"]["total"] == 1  # a condition is not read for a time
    assert body["passages"]["total"] == 1  # and this version has no recorded document date


def test_the_list_is_cut_at_the_limit_and_says_so(app_client: TestClient) -> None:
    _, subject = _prepared(app_client)
    body = _found(app_client, subject, "chest or hypertension or glucose or metformin", limit=2)
    assert len(body["facts"]["items"]) == 2 or body["facts"]["truncated"] is False
    wide = _found(app_client, subject, "appendectomy or metformin or glucose", limit=1)
    assert (len(wide["facts"]["items"]), wide["facts"]["total"], wide["facts"]["truncated"]) == (
        1,
        3,
        True,
    )


@pytest.mark.parametrize("limit", [0, 101, -1])
def test_the_limit_has_bounds(app_client: TestClient, limit: int) -> None:
    _, subject = _prepared(app_client, extract=False)
    assert search(app_client, subject, "pain", limit=limit).status_code == 422


# --- errors -------------------------------------------------------------------------------------


@pytest.mark.parametrize("phrase", ["   ", "!!!", "-fever", "pain or -fever"])
def test_a_phrase_with_no_word_to_look_for_is_refused(app_client: TestClient, phrase: str) -> None:
    _, subject = _prepared(app_client, extract=False)
    response = search(app_client, subject, phrase)
    assert (response.status_code, response.json()["code"]) == (422, "invalid_query")
    assert response.headers["content-type"].startswith("application/problem+json")


def test_a_missing_empty_or_overlong_phrase_is_a_validation_problem(
    app_client: TestClient,
) -> None:
    _, subject = _prepared(app_client, extract=False)
    assert app_client.get(f"{API}/subjects/{subject}/search").status_code == 422
    assert search(app_client, subject, "").status_code == 422
    assert search(app_client, subject, "x" * 201).status_code == 422


def test_an_error_never_repeats_the_phrase(app_client: TestClient) -> None:
    _, subject = _prepared(app_client, extract=False)
    secret = "zzsecretzz-" * 3
    response = search(app_client, subject, f"-{secret}")
    assert response.status_code == 422
    assert "zzsecret" not in response.text


def test_an_unknown_subject_is_not_found(app_client: TestClient) -> None:
    response = search(app_client, "00000000-0000-0000-0000-000000000000", "pain")
    assert (response.status_code, response.json()["code"]) == (404, "subject_not_found")


def test_a_range_that_ends_before_it_starts_is_refused(app_client: TestClient) -> None:
    _, subject = _prepared(app_client, extract=False)
    response = search(app_client, subject, "pain", date_from="2024-05-01", date_to="2024-04-01")
    assert (response.status_code, response.json()["code"]) == (422, "invalid_date_range")


@pytest.mark.parametrize(
    "phrase",
    ["'; DROP TABLE text_chunk; --", "pain' OR '1'='1", "pain & ! | ( ) <-> :*", "\\", "ไทย"],
)
def test_a_phrase_is_only_ever_data(app_client: TestClient, phrase: str) -> None:
    _, subject = _prepared(app_client, extract=False)
    response = search(app_client, subject, phrase)
    assert response.status_code in (200, 422), response.text
    if response.status_code == 422:
        assert response.json()["code"] == "invalid_query"
    assert _found(app_client, subject, "chest")["passages"]["total"] == 1  # nothing was harmed


# --- scope: one subject -------------------------------------------------------------------------


def test_a_search_is_inside_the_subject_named_and_nowhere_else(app_client: TestClient) -> None:
    mine_document, mine = _prepared(app_client, "SYN-MINE")
    other_document, other = _prepared(app_client, "SYN-OTHER")
    phrase = "chest or hypertension or metformin or appendectomy"
    for subject, document, elsewhere in (
        (mine, mine_document, other_document),
        (other, other_document, mine_document),
    ):
        body = _found(app_client, subject, phrase)
        assert body["passages"]["total"] >= 2
        assert body["facts"]["total"] >= 3
        assert {h["document"]["document_id"] for h in body["passages"]["items"]} == {document["id"]}
        assert {h["fact"]["subject_id"] for h in body["facts"]["items"]} == {subject}
        assert {h["document"]["document_id"] for h in body["facts"]["items"]} == {document["id"]}
        assert elsewhere["id"] not in str(body)


def test_a_document_with_no_subject_is_in_no_search(app_client: TestClient) -> None:
    _, subject = _prepared(app_client, extract=False)
    created_document(app_client, b"Unassigned note about hypertension.", "loose.txt")
    assert _found(app_client, subject, "unassigned")["passages"]["total"] == 0


def test_the_only_search_paths_are_inside_a_subject(client: TestClient) -> None:
    """There is no endpoint that searches across subjects, and no purpose parameter."""
    paths = client.app.openapi()["paths"]  # type: ignore[attr-defined]
    searching = {path for path in paths if "search" in path}
    assert searching == {f"{API}/subjects/{{subject_id}}/search"}
    parameters = {
        p["name"] for p in paths[f"{API}/subjects/{{subject_id}}/search"]["get"]["parameters"]
    }
    assert "purpose" not in parameters
    assert {"subject_id", "q"} <= parameters


def test_an_evaluation_subject_is_searched_by_naming_it(app_client: TestClient) -> None:
    made = app_client.post(
        f"{API}/synthetic/batches",
        json={
            "seed": 11,
            "subjects": 1,
            "documents_per_subject": 1,
            "noise_level": 0,
            "purpose": "evaluation",
        },
    )
    assert made.status_code == 201, made.text
    batch = made.json()["id"]
    (generated,) = app_client.get(
        f"{API}/subjects", params={"synthetic_batch_id": batch, "purpose": "all"}
    ).json()["items"]
    assert generated["purpose"] == "evaluation"
    (document,) = app_client.get(f"{API}/documents", params={"subject_id": generated["id"]}).json()[
        "items"
    ]
    assert start_parse(app_client, document).status_code == 202
    run_worker(app_client)
    assert start_chunk(app_client, document).status_code == 202
    run_worker(app_client)
    # a word every generated note has: its own first line says so
    body = _found(app_client, generated["id"], "synthetic")
    assert body["passages"]["total"] >= 1
    assert {h["document"]["document_id"] for h in body["passages"]["items"]} == {document["id"]}
    # and a research subject's search of the same word does not see it
    research = create_subject(app_client, "SYN-RESEARCH")
    assert _found(app_client, research["id"], "synthetic")["passages"]["total"] == 0


# --- privacy ------------------------------------------------------------------------------------


def test_a_response_is_never_cached(app_client: TestClient) -> None:
    _, subject = _prepared(app_client, extract=False)
    assert search(app_client, subject, "pain").headers["cache-control"] == "private, no-store"


def test_the_phrase_and_the_text_are_never_written_to_a_log(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    sentinel = "ZQXJSENTINELWORD"
    note = f"Synthetic note.\n\nThe {sentinel} appears here in the text.".encode()
    with caplog.at_level(logging.DEBUG):
        _, subject = _prepared(app_client, note=note, extract=False)
        body = _found(app_client, subject, sentinel.lower())
        refused = search(app_client, subject, f"-{sentinel}")
    logged = "\n".join(
        JsonFormatter().format(r) for r in caplog.records if r.name.startswith("medatlas")
    )
    assert body["passages"]["total"] == 1
    assert refused.status_code == 422
    assert sentinel not in logged
    assert sentinel.lower() not in logged
    assert sentinel in str(body)  # the one place it is meant to be
