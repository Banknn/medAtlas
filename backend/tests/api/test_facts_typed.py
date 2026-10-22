"""The facts API with observations, medication statements, and their time (ADR-0017).

What must hold: a condition's JSON is exactly what it was before observations existed; every fact
says what it is (its type, origin, state, and certainty); an observation and a medication statement
carry their time and how it was obtained; a medication statement is never presented as an order; and
the facts endpoints are the only place the document's words appear.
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

RECORDED_MODEL = "recorded-model-1"
NOTE = (
    b"SYNTHETIC. Collected: 2024-03-04 08:15.\n\n"
    b"Haemoglobin 118 g/L 120 - 155 Low\nSodium 136 mmol/L\n\n"
    b"Metformin 500 mg orally twice daily (resumed). Ramipril 5 mg once daily.\n\n"
    b"Seen two weeks ago for a cough."
)
ANSWER = reply(
    proposal("p4", "cough"),
    observations=(
        observation_proposal(
            "p2",
            "Haemoglobin 118 g/L 120 - 155 Low",
            "Haemoglobin",
            "118",
            unit="g/L",
            reference_range="120 - 155",
            flag="Low",
            time=time_proposal("p1", "Collected: 2024-03-04 08:15", "2024-03-04 08:15"),
        ),
        observation_proposal("p2", "Sodium 136 mmol/L", "Sodium", "136", unit="mmol/L"),
    ),
    medications=(
        medication_proposal(
            "p3",
            "Metformin 500 mg orally twice daily (resumed)",
            "Metformin",
            dose="500 mg",
            route="orally",
            frequency="twice daily",
            status="taking",
            status_words="resumed",
            time=time_proposal("p4", "Seen two weeks ago", "two weeks ago"),
        ),
        medication_proposal(
            "p3", "Ramipril 5 mg once daily", "Ramipril", dose="5 mg", frequency="once daily"
        ),
    ),
)

# The exact members of a condition as M5a returned it. None may be taken away or renamed.
M5A_CONDITION_KEYS = {
    "id",
    "subject_id",
    "fact_type",
    "origin",
    "verification_state",
    "certainty",
    "polarity",
    "experiencer",
    "modality",
    "condition_text",
    "revision_number",
    "created_at",
    "producer",
    "evidence",
}
# A condition has exactly these members, and still has them after M6: the number of a fact's latest
# decision is on the review item, never on a fact (ADR-0018 D1, keeping ADR-0017's promise).
M5A_PRODUCER_KEYS = {
    "run_id",
    "component_name",
    "component_version",
    "provider",
    "model",
    "finished_at",
}
M5A_EVIDENCE_KEYS = {
    "id",
    "role",
    "processing_run_id",
    "segment_id",
    "segment_path",
    "parse_run_id",
    "start_offset",
    "end_offset",
    "quote",
    "segment_text",
}


def _extracted(client: TestClient, **date: str) -> dict[str, Any]:
    document = created_document(client, NOTE, "note.txt", **date)
    assert assign(client, document["id"], create_subject(client)["id"]).status_code == 201
    assert start_parse(client, document).status_code == 202
    assert run_worker(client) == 1
    assert start_extract(client, document).status_code == 202
    stage = extract_stage.make_stage(always(ANSWER, name="replay"), model=RECORDED_MODEL)
    assert run_worker(client, stage) == 1
    return document


def _facts(client: TestClient, document: dict[str, Any], **params: Any) -> list[dict[str, Any]]:
    response = facts(client, document, **params)
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def _named(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for item in items:
        found[str(item.get("condition_text") or item.get("name") or item.get("substance"))] = item
    return found


# --- every type is listed, each as what it is ----------------------------------------------------


def test_the_list_shows_conditions_observations_and_medication_statements(
    app_client: TestClient,
) -> None:
    items = _facts(app_client, _extracted(app_client))
    assert sorted(i["fact_type"] for i in items) == [
        "condition",
        "medication_statement",
        "medication_statement",
        "observation",
        "observation",
    ]
    for item in items:  # all three dimensions are on every fact, whatever its type
        assert (item["origin"], item["verification_state"]) == ("ai_extracted", "unverified")
        assert item["certainty"] in {"stated", "hedged", "unknown"}
        assert item["producer"]["component_name"] == "extract_facts"


def test_a_conditions_json_keeps_every_member_it_had_before_observations_existed(
    app_client: TestClient,
) -> None:
    named = _named(_facts(app_client, _extracted(app_client)))
    condition = named["cough"]
    assert set(condition) == M5A_CONDITION_KEYS
    assert set(condition["producer"]) == M5A_PRODUCER_KEYS
    assert all(set(evidence) == M5A_EVIDENCE_KEYS for evidence in condition["evidence"])
    assert "temporal" not in condition  # a condition has no time in M5b: it was never assessed


def test_an_observation_is_the_notes_own_words_with_its_time_and_both_kinds_of_evidence(
    app_client: TestClient,
) -> None:
    observation = _named(_facts(app_client, _extracted(app_client)))["Haemoglobin"]
    assert (observation["name"], observation["value_text"], observation["unit"]) == (
        "Haemoglobin",
        "118",
        "g/L",
    )
    assert (observation["reference_range"], observation["flag"]) == ("120 - 155", "Low")
    assert observation["value_numeric"] == "118"  # the exact number, as text
    temporal = observation["temporal"]
    assert temporal["basis"] == "stated_date"
    assert temporal["phrase"] == "2024-03-04 08:15"
    assert temporal["start"] == {"value": "2024-03-04", "precision": "day"}
    assert temporal["end"] == {"value": "2024-03-04", "precision": "day"}
    assert (temporal["precision"], temporal["anchor"]) == ("day", None)
    assert temporal["resolver_version"] == "1"

    roles = sorted(e["role"] for e in observation["evidence"])
    assert roles == ["context", "supports"]
    (context,) = [e for e in observation["evidence"] if e["role"] == "context"]
    assert temporal["phrase_evidence_id"] == context["id"]
    assert context["quote"] == "Collected: 2024-03-04 08:15"  # the time's own words and place
    assert context["segment_path"] == "p1"


def test_a_time_the_note_does_not_state_says_so_and_has_no_dates(app_client: TestClient) -> None:
    sodium = _named(_facts(app_client, _extracted(app_client)))["Sodium"]
    assert sodium["temporal"] == {
        "basis": "not_stated",
        "certainty": "unknown",
        "phrase": None,
        "phrase_evidence_id": None,
        "start": None,
        "end": None,
        "precision": None,
        "anchor": None,
        "resolver_version": "1",
    }


def test_a_relative_time_with_no_recorded_date_is_kept_unresolved(app_client: TestClient) -> None:
    metformin = _named(_facts(app_client, _extracted(app_client)))["Metformin"]
    temporal = metformin["temporal"]
    assert (temporal["basis"], temporal["phrase"]) == ("unresolved", "two weeks ago")
    assert (temporal["start"], temporal["end"], temporal["anchor"]) == (None, None, None)


def test_a_relative_time_is_resolved_against_the_recorded_date_and_names_it(
    app_client: TestClient,
) -> None:
    document = _extracted(app_client, document_date="2024-03-18", document_date_precision="day")
    temporal = _named(_facts(app_client, document))["Metformin"]["temporal"]
    assert temporal["basis"] == "relative_to_document_date"
    assert temporal["start"] == {"value": "2024-03-04", "precision": "day"}
    assert temporal["end"] == {"value": "2024-03-10", "precision": "day"}
    assert temporal["anchor"] == {"value": "2024-03-18", "precision": "day"}


def test_a_month_precision_date_is_shown_as_a_month_never_a_made_up_day(
    app_client: TestClient,
) -> None:
    note = (
        b"SYNTHETIC. Visit in 2024-03.\n\nSodium 136 mmol/L in March 2024\n\n"
        b"Potassium 4.3 mmol/L in 2023"
    )
    document = created_document(app_client, note, "month.txt")
    assign(app_client, document["id"], create_subject(app_client)["id"])
    start_parse(app_client, document)
    run_worker(app_client)
    start_extract(app_client, document)
    answer = reply(
        observations=(
            observation_proposal(
                "p2",
                "Sodium 136 mmol/L in March 2024",
                "Sodium",
                "136",
                unit="mmol/L",
                time=time_proposal("p2", "in March 2024"),
            ),
            observation_proposal(
                "p3",
                "Potassium 4.3 mmol/L in 2023",
                "Potassium",
                "4.3",
                unit="mmol/L",
                time=time_proposal("p3", "in 2023"),
            ),
        )
    )
    run_worker(
        app_client, extract_stage.make_stage(always(answer, name="replay"), model=RECORDED_MODEL)
    )
    named = _named(_facts(app_client, document))
    sodium, potassium = named["Sodium"]["temporal"], named["Potassium"]["temporal"]
    assert (sodium["start"], sodium["end"], sodium["precision"]) == (
        {"value": "2024-03", "precision": "month"},
        {"value": "2024-03", "precision": "month"},
        "month",
    )
    assert (potassium["start"], potassium["end"]) == (
        {"value": "2023", "precision": "year"},
        {"value": "2023", "precision": "year"},
    )


def test_a_medication_statement_is_information_with_a_status_only_where_the_note_gave_one(
    app_client: TestClient,
) -> None:
    named = _named(_facts(app_client, _extracted(app_client)))
    metformin, ramipril = named["Metformin"], named["Ramipril"]
    assert (metformin["status"], metformin["status_text"]) == ("taking", "resumed")
    assert (metformin["dose"], metformin["route"], metformin["frequency"]) == (
        "500 mg",
        "orally",
        "twice daily",
    )
    assert (ramipril["status"], ramipril["status_text"]) == (None, None)
    for item in (metformin, ramipril):  # nothing here can be read as an instruction
        assert item["verification_state"] == "unverified"
        assert not {"order", "prescription", "recommendation", "instruction"} & set(item)


# --- filtering, one fact, and caching -----------------------------------------------------------


@pytest.mark.parametrize(
    ("fact_type", "expected"),
    [("condition", 1), ("observation", 2), ("medication_statement", 2)],
)
def test_the_list_can_be_limited_to_one_type(
    app_client: TestClient, fact_type: str, expected: int
) -> None:
    items = _facts(app_client, _extracted(app_client), fact_type=fact_type)
    assert len(items) == expected
    assert {i["fact_type"] for i in items} == {fact_type}


def test_a_page_of_one_type_has_its_own_cursor(app_client: TestClient) -> None:
    document = _extracted(app_client)
    first = facts(app_client, document, fact_type="observation", limit=1).json()
    assert [i["fact_type"] for i in first["items"]] == ["observation"]
    assert first["next_cursor"] == "1"
    second = facts(
        app_client, document, fact_type="observation", limit=1, cursor=first["next_cursor"]
    ).json()
    assert [i["fact_type"] for i in second["items"]] == ["observation"]
    assert second["next_cursor"] is None
    assert first["items"][0]["id"] != second["items"][0]["id"]


def test_a_type_that_does_not_exist_is_a_client_error(app_client: TestClient) -> None:
    assert facts(app_client, _extracted(app_client), fact_type="allergy").status_code == 422


def test_one_fact_of_each_type_can_be_read_by_its_id(app_client: TestClient) -> None:
    items = _facts(app_client, _extracted(app_client))
    for item in items:
        response = app_client.get(f"{API}/facts/{item['id']}")
        assert response.status_code == 200
        assert response.json() == item
        assert response.headers["cache-control"] == "private, no-store"


def test_no_fact_of_any_type_carries_a_decision_number(app_client: TestClient) -> None:
    """ADR-0018 D1: a fact's JSON, listed or read by id, says nothing of its decisions."""
    items = _facts(app_client, _extracted(app_client))
    assert {item["fact_type"] for item in items} == {
        "condition",
        "observation",
        "medication_statement",
    }
    for item in items:
        assert "decision_number" not in item
        assert "decision_number" not in app_client.get(f"{API}/facts/{item['id']}").json()


def test_listings_are_never_cached(app_client: TestClient) -> None:
    response = facts(app_client, _extracted(app_client))
    assert response.headers["cache-control"] == "private, no-store"


# --- the contract -------------------------------------------------------------------------------


def test_the_contract_says_a_fact_is_one_of_five_told_apart_by_its_type(
    app_client: TestClient,
) -> None:
    schemas = app_client.app.openapi()["components"]["schemas"]  # type: ignore[attr-defined]
    page = schemas["FactPageResponse"]["properties"]["items"]["items"]
    assert page["discriminator"]["propertyName"] == "fact_type"
    assert set(page["discriminator"]["mapping"]) == {
        "condition",
        "observation",
        "medication_statement",
        "procedure",
        "event",
    }
    assert set(schemas["ConditionFactResponse"]["properties"]) == M5A_CONDITION_KEYS
    assert "temporal" in schemas["ObservationFactResponse"]["required"]
    assert "temporal" in schemas["MedicationStatementFactResponse"]["required"]
    assert "temporal" not in schemas["ConditionFactResponse"]["properties"]


def test_the_contract_gives_no_fact_a_decision_number(app_client: TestClient) -> None:
    """ADR-0018 D1: the number is on the review item (tested with the review endpoints)."""
    schemas = app_client.app.openapi()["components"]["schemas"]  # type: ignore[attr-defined]
    for name in (
        "ConditionFactResponse",
        "ObservationFactResponse",
        "MedicationStatementFactResponse",
    ):
        assert "decision_number" not in schemas[name]["properties"], name
        assert "decision_number" not in schemas[name].get("required", []), name


# --- privacy ------------------------------------------------------------------------------------


def test_the_notes_words_reach_the_facts_endpoints_and_nothing_else(
    app_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    sentinel_value, sentinel_drug, sentinel_time = "VALUE-9731", "SENTINELDRUG", "SENTINEL-WHEN"
    note = (
        f"SYNTHETIC. {sentinel_time}.\n\nAssay {sentinel_value} units\n\n"
        f"{sentinel_drug} 5 mg once daily"
    ).encode()
    document = created_document(app_client, note, "note.txt")
    assign(app_client, document["id"], create_subject(app_client)["id"])
    start_parse(app_client, document)
    run_worker(app_client)
    run = start_extract(app_client, document).json()
    answer = reply(
        observations=(
            observation_proposal(
                "p2",
                f"Assay {sentinel_value} units",
                "Assay",
                sentinel_value,
                time=time_proposal("p1", sentinel_time),
            ),
        ),
        medications=(
            medication_proposal(
                "p3", f"{sentinel_drug} 5 mg once daily", sentinel_drug, dose="5 mg"
            ),
        ),
    )
    with caplog.at_level(logging.DEBUG):
        run_worker(
            app_client,
            extract_stage.make_stage(always(answer, name="replay"), model=RECORDED_MODEL),
        )
    formatter = JsonFormatter()
    logged = "\n".join(formatter.format(r) for r in caplog.records if r.name.startswith("medatlas"))
    for sentinel in (sentinel_value, sentinel_drug, sentinel_time):
        assert sentinel not in logged
    finished = app_client.get(f"{API}/processing-runs/{run['id']}").json()
    assert finished["status"] == "succeeded"
    for sentinel in (sentinel_value, sentinel_drug, sentinel_time):
        assert sentinel not in str(finished)
    assert sentinel_value in str(_facts(app_client, document))  # the one place it is meant to be
