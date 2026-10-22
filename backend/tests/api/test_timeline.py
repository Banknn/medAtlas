"""The timeline API (M8, ADR-0021): a subject's facts in the order of the time they state.

What must hold: dated facts come first in time order and keep the precision they were stated with;
every fact off the line says why (the document states no time, states words that could not be
placed, or this kind of fact is not read for a time) and these reasons are never merged; the
default view leaves out what a reviewer rejected; a date range never removes a fact that has no
date; nothing is cut without saying so; and every item still carries its origin, state, and
certainty. The order says when documents state things happened, and nothing else.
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
    "Admitted: 2024-03-04. Discharged: 2024-03-09.\n\n"
    "Appendectomy in 1989. Colonoscopy in March 2021. Chest radiograph on admission.\n\n"
    "Metformin 500 mg daily since 2019. Aspirin 75 mg daily.\n\n"
    "Hypertension is noted. Glucose 11.2 mmol/L. Seen two weeks ago."
)
ANSWER = reply(
    proposal("p4", "Hypertension"),
    observations=(observation_proposal("p4", "Glucose 11.2 mmol/L", "Glucose", "11.2"),),
    medications=(
        medication_proposal(
            "p3",
            "Metformin 500 mg daily since 2019",
            "Metformin",
            dose="500 mg",
            time=time_proposal("p3", "since 2019"),
        ),
        medication_proposal("p3", "Aspirin 75 mg daily", "Aspirin", dose="75 mg"),
    ),
    procedures=(
        procedure_proposal(
            "p2",
            "Appendectomy in 1989",
            "Appendectomy",
            modality="historical",
            time=time_proposal("p2", "in 1989"),
        ),
        procedure_proposal(
            "p2", "Colonoscopy in March 2021", "Colonoscopy", time=time_proposal("p2", "March 2021")
        ),
        procedure_proposal(
            "p2",
            "Chest radiograph on admission",
            "Chest radiograph",
            time=time_proposal("p2", "on admission"),
        ),
    ),
    events=(
        event_proposal(
            "p1", "Admitted: 2024-03-04", "Admitted", time=time_proposal("p1", "2024-03-04")
        ),
        event_proposal(
            "p1", "Discharged: 2024-03-09", "Discharged", time=time_proposal("p1", "2024-03-09")
        ),
        event_proposal(
            "p4", "Seen two weeks ago", "Seen", time=time_proposal("p4", "two weeks ago")
        ),
    ),
)

# Dated facts in time order (ties broken by the end, an unknown end last), then undated facts in the
# order they were extracted (conditions, observations, medications, procedures, events).
DATED = ["Appendectomy", "Metformin", "Colonoscopy", "Admitted", "Seen", "Discharged"]
UNDATED = [
    ("Hypertension", "not_read"),
    ("Glucose", "not_stated"),
    ("Aspirin", "not_stated"),
    ("Chest radiograph", "unresolved"),
]


def _title(item: dict[str, Any]) -> str:
    fact = item["fact"]
    for key in ("condition_text", "name", "substance", "procedure_text", "event_text"):
        if key in fact:
            return str(fact[key])
    raise AssertionError("a fact with no wording")


def _extracted(client: TestClient, label: str = "SYN-0001") -> tuple[dict[str, Any], str]:
    subject = create_subject(client, label)
    document = created_document(
        client,
        NOTE.encode(),
        "note.txt",
        document_date="2024-03-18",
        document_date_precision="day",
    )
    assert assign(client, document["id"], subject["id"]).status_code == 201
    assert start_parse(client, document).status_code == 202
    assert run_worker(client) == 1
    assert start_extract(client, document).status_code == 202
    stage = extract_stage.make_stage(always(ANSWER, name="replay"), model=RECORDED_MODEL)
    assert run_worker(client, stage) == 1
    return document, subject["id"]


def _timeline(client: TestClient, subject_id: str, **params: Any) -> dict[str, Any]:
    response = client.get(f"{API}/subjects/{subject_id}/timeline", params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _decide(client: TestClient, item: dict[str, Any], decision: str, **body: Any) -> None:
    payload = {"decision": decision, **body}
    response = client.post(f"{API}/facts/{item['fact']['id']}/decisions", json=payload)
    assert response.status_code == 201, response.text


def _by_title(timeline: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {_title(item): item for item in timeline["items"]}


# --- order, precision, and the reasons a fact is off the line -----------------------------------


def test_dated_facts_come_first_in_time_order_and_undated_ones_follow(
    app_client: TestClient,
) -> None:
    _, subject = _extracted(app_client)
    timeline = _timeline(app_client, subject)
    titles = [_title(item) for item in timeline["items"]]
    assert titles == DATED + [title for title, _ in UNDATED]
    assert [item["placement"]["kind"] for item in timeline["items"]] == ["dated"] * 6 + [
        "undated"
    ] * 4
    assert (timeline["total"], timeline["truncated"], timeline["subject_id"]) == (
        10,
        False,
        subject,
    )


def test_every_fact_off_the_line_says_why_and_the_reasons_are_never_merged(
    app_client: TestClient,
) -> None:
    _, subject = _extracted(app_client)
    items = _by_title(_timeline(app_client, subject))
    for title, reason in UNDATED:
        assert items[title]["placement"] == {"kind": "undated", "undated_reason": reason}, title
    for title in DATED:
        assert items[title]["placement"] == {"kind": "dated", "undated_reason": None}, title
    # The three reasons are three different facts about the record, and each is present.
    assert {reason for _, reason in UNDATED} == {"not_read", "not_stated", "unresolved"}
    # An unresolved time still shows its words; a condition has no time object at all.
    assert items["Chest radiograph"]["fact"]["temporal"]["phrase"] == "on admission"
    assert items["Chest radiograph"]["fact"]["temporal"]["basis"] == "unresolved"
    assert "temporal" not in items["Hypertension"]["fact"]
    assert items["Aspirin"]["fact"]["temporal"]["basis"] == "not_stated"


def test_a_dated_fact_keeps_the_precision_it_was_stated_with(app_client: TestClient) -> None:
    _, subject = _extracted(app_client)
    items = _by_title(_timeline(app_client, subject))

    def span(title: str) -> tuple[Any, Any, Any]:
        temporal = items[title]["fact"]["temporal"]
        return temporal["start"], temporal["end"], temporal["precision"]

    assert span("Appendectomy") == (
        {"value": "1989", "precision": "year"},
        {"value": "1989", "precision": "year"},
        "year",
    )
    assert span("Colonoscopy")[2] == "month"
    assert span("Colonoscopy")[0] == {"value": "2021-03", "precision": "month"}
    assert span("Admitted")[2] == "day"
    assert span("Admitted")[0] == {"value": "2024-03-04", "precision": "day"}
    # "two weeks ago", worked out from the recorded document date, is a whole week and says so.
    seen = items["Seen"]["fact"]["temporal"]
    assert seen["basis"] == "relative_to_document_date"
    assert seen["anchor"] == {"value": "2024-03-18", "precision": "day"}
    assert (seen["start"]["value"], seen["end"]["value"]) == ("2024-03-04", "2024-03-10")


def test_a_period_with_no_stated_end_is_open_and_is_not_given_one(app_client: TestClient) -> None:
    _, subject = _extracted(app_client)
    metformin = _by_title(_timeline(app_client, subject))["Metformin"]["fact"]["temporal"]
    assert metformin["start"] == {"value": "2019", "precision": "year"}
    assert metformin["end"] is None


def test_facts_starting_together_are_ordered_by_their_end(app_client: TestClient) -> None:
    """Admitted (one day) comes before Seen (a week) though both start on 4 March."""
    _, subject = _extracted(app_client)
    titles = [_title(i) for i in _timeline(app_client, subject)["items"]]
    assert titles.index("Admitted") < titles.index("Seen") < titles.index("Discharged")


# --- what every item carries ---------------------------------------------------------------------


def test_every_item_carries_its_origin_state_certainty_evidence_and_document(
    app_client: TestClient,
) -> None:
    document, subject = _extracted(app_client)
    response = app_client.get(f"{API}/subjects/{subject}/timeline")
    assert response.headers["cache-control"] == "private, no-store"
    for item in response.json()["items"]:
        fact = item["fact"]
        assert fact["origin"] == "ai_extracted"
        assert fact["verification_state"] == "unverified"
        assert fact["certainty"] in {"stated", "hedged", "unknown"}
        assert [e for e in fact["evidence"] if e["role"] == "supports"]
        assert fact["producer"]["component_name"] == "extract_facts"
        assert item["document"] == {
            "document_id": document["id"],
            "version_id": document["latest_version"]["id"],
            "file_name": "note.txt",
            "document_type": document["document_type"],
        }


def test_an_item_is_exactly_the_fact_the_facts_endpoint_returns(app_client: TestClient) -> None:
    _, subject = _extracted(app_client)
    for item in _timeline(app_client, subject)["items"]:
        assert app_client.get(f"{API}/facts/{item['fact']['id']}").json() == item["fact"]


# --- filters -------------------------------------------------------------------------------------


def test_the_default_view_leaves_out_what_a_reviewer_rejected(app_client: TestClient) -> None:
    _, subject = _extracted(app_client)
    items = _by_title(_timeline(app_client, subject))
    _decide(app_client, items["Seen"], "reject", reason="not an event")

    default = _by_title(_timeline(app_client, subject))
    assert "Seen" not in default
    assert _timeline(app_client, subject)["total"] == 9

    only_rejected = _timeline(app_client, subject, verification_state="rejected")
    assert [_title(i) for i in only_rejected["items"]] == ["Seen"]
    assert only_rejected["items"][0]["fact"]["verification_state"] == "rejected"

    everything = _timeline(
        app_client,
        subject,
        verification_state=["unverified", "verified", "corrected", "rejected"],
    )
    assert everything["total"] == 10


def test_verified_only_shows_what_a_person_confirmed(app_client: TestClient) -> None:
    _, subject = _extracted(app_client)
    items = _by_title(_timeline(app_client, subject))
    _decide(app_client, items["Admitted"], "verify")
    _decide(
        app_client,
        items["Discharged"],
        "correct",
        reason="the note says discharge home",
        correction={
            "fact_type": "event",
            "event_text": "Discharged home",
            "polarity": "affirmed",
            "experiencer": "subject",
            "modality": "actual",
            "certainty": "stated",
        },
    )
    confirmed = _timeline(app_client, subject, verification_state=["verified", "corrected"])
    assert [_title(i) for i in confirmed["items"]] == ["Admitted", "Discharged home"]
    # A corrected fact keeps the time of the extraction (a time is not corrected).
    corrected = confirmed["items"][1]["fact"]
    assert corrected["verification_state"] == "corrected"
    assert corrected["temporal"]["start"]["value"] == "2024-03-09"


def test_the_timeline_can_be_limited_to_some_kinds(app_client: TestClient) -> None:
    _, subject = _extracted(app_client)
    kinds = _timeline(app_client, subject, fact_type=["procedure", "event"])
    assert {i["fact"]["fact_type"] for i in kinds["items"]} == {"procedure", "event"}
    assert kinds["total"] == 6
    only_conditions = _timeline(app_client, subject, fact_type="condition")
    assert [_title(i) for i in only_conditions["items"]] == ["Hypertension"]


def test_a_date_range_keeps_the_dated_facts_whose_period_overlaps_it(
    app_client: TestClient,
) -> None:
    _, subject = _extracted(app_client)
    march_2024 = _timeline(app_client, subject, date_from="2024-03-01", date_to="2024-03-31")
    dated = [_title(i) for i in march_2024["items"] if i["placement"]["kind"] == "dated"]
    # Metformin's period began in 2019 and has no stated end, so it is not known to have stopped.
    assert dated == ["Metformin", "Admitted", "Seen", "Discharged"]

    one_day = _timeline(app_client, subject, date_from="2024-03-10", date_to="2024-03-10")
    assert [_title(i) for i in one_day["items"] if i["placement"]["kind"] == "dated"] == [
        "Metformin",
        "Seen",
    ]

    old = _timeline(app_client, subject, date_from="1980-01-01", date_to="2000-12-31")
    assert [_title(i) for i in old["items"] if i["placement"]["kind"] == "dated"] == [
        "Appendectomy"
    ]


def test_a_date_range_never_removes_a_fact_that_has_no_date(app_client: TestClient) -> None:
    _, subject = _extracted(app_client)
    nothing_dated = _timeline(app_client, subject, date_from="1900-01-01", date_to="1900-01-02")
    assert [i["placement"]["kind"] for i in nothing_dated["items"]] == ["undated"] * 4
    assert [(_title(i), i["placement"]["undated_reason"]) for i in nothing_dated["items"]] == (
        UNDATED
    )


def test_one_open_bound_is_enough(app_client: TestClient) -> None:
    _, subject = _extracted(app_client)
    from_2022 = _timeline(app_client, subject, date_from="2022-01-01")
    assert [_title(i) for i in from_2022["items"] if i["placement"]["kind"] == "dated"] == [
        "Metformin",
        "Admitted",
        "Seen",
        "Discharged",
    ]
    until_2000 = _timeline(app_client, subject, date_to="2000-01-01")
    assert [_title(i) for i in until_2000["items"] if i["placement"]["kind"] == "dated"] == [
        "Appendectomy"
    ]


# --- limits and errors ---------------------------------------------------------------------------


def test_a_list_cut_at_the_limit_says_so_and_says_how_many_matched(
    app_client: TestClient,
) -> None:
    _, subject = _extracted(app_client)
    cut = _timeline(app_client, subject, limit=3)
    assert [_title(i) for i in cut["items"]] == DATED[:3]
    assert (cut["total"], cut["truncated"]) == (10, True)
    whole = _timeline(app_client, subject, limit=10)
    assert (whole["total"], whole["truncated"], len(whole["items"])) == (10, False, 10)


def test_a_subject_with_no_facts_has_an_empty_timeline(app_client: TestClient) -> None:
    subject = create_subject(app_client, "SYN-0009")["id"]
    assert _timeline(app_client, subject) == {
        "subject_id": subject,
        "items": [],
        "total": 0,
        "truncated": False,
    }


def test_an_unknown_subject_is_not_found(app_client: TestClient) -> None:
    response = app_client.get(f"{API}/subjects/00000000-0000-0000-0000-000000000000/timeline")
    assert (response.status_code, response.json()["code"]) == (404, "subject_not_found")


@pytest.mark.parametrize(
    ("params", "code"),
    [
        ({"date_from": "2024-03-10", "date_to": "2024-03-01"}, "invalid_date_range"),
        ({"date_from": "yesterday"}, "validation_error"),
        ({"fact_type": "allergy"}, "validation_error"),
        ({"verification_state": "approved"}, "validation_error"),
        ({"limit": 0}, "validation_error"),
        ({"limit": 501}, "validation_error"),
    ],
)
def test_a_request_we_cannot_answer_is_refused_with_a_code(
    app_client: TestClient, params: dict[str, Any], code: str
) -> None:
    subject = create_subject(app_client)["id"]
    response = app_client.get(f"{API}/subjects/{subject}/timeline", params=params)
    assert (response.status_code, response.json()["code"]) == (422, code)


def test_a_subject_sees_only_its_own_facts(app_client: TestClient) -> None:
    _, first = _extracted(app_client, "SYN-0001")
    other = create_subject(app_client, "SYN-0002")["id"]
    assert _timeline(app_client, other)["items"] == []
    assert _timeline(app_client, first)["total"] == 10


# --- the contract and privacy --------------------------------------------------------------------


def test_the_contract_describes_the_timeline(app_client: TestClient) -> None:
    spec = app_client.app.openapi()  # type: ignore[attr-defined]
    operation = spec["paths"]["/api/v1/subjects/{subject_id}/timeline"]["get"]
    assert operation["operationId"] == "getSubjectTimeline"
    # The rule for a period with no stated end is part of the contract's own words.
    assert "treated as continuing after its start" in operation["description"]
    assert "never a made-up day" in operation["description"]
    parameters = {p["name"] for p in operation["parameters"]}
    assert parameters == {
        "subject_id",
        "fact_type",
        "verification_state",
        "date_from",
        "date_to",
        "limit",
    }
    schemas = spec["components"]["schemas"]
    item = schemas["TimelineItemResponse"]
    assert set(item["required"]) == {"placement", "document", "fact"}
    assert set(item["properties"]["fact"]["discriminator"]["mapping"]) == {
        "condition",
        "observation",
        "medication_statement",
        "procedure",
        "event",
    }
    assert schemas["TimelinePlacementResponse"]["properties"]["undated_reason"]["anyOf"]


def test_the_notes_words_reach_the_timeline_and_no_log(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    sentinel = "SENTINELPROCEDURE"
    note = f"SYNTHETIC.\n\n{sentinel} in 2015.".encode()
    subject = create_subject(app_client)["id"]
    document = created_document(app_client, note, "note.txt")
    assign(app_client, document["id"], subject)
    start_parse(app_client, document)
    run_worker(app_client)
    start_extract(app_client, document)
    answer = reply(
        procedures=(
            procedure_proposal(
                "p2", f"{sentinel} in 2015", sentinel, time=time_proposal("p2", "in 2015")
            ),
        )
    )
    with caplog.at_level(logging.DEBUG):
        run_worker(
            app_client,
            extract_stage.make_stage(always(answer, name="replay"), model=RECORDED_MODEL),
        )
        timeline = _timeline(app_client, subject)
    formatter = JsonFormatter()
    logged = "\n".join(formatter.format(r) for r in caplog.records if r.name.startswith("medatlas"))
    assert sentinel not in logged
    assert sentinel in str(timeline)  # the one place it is meant to be
