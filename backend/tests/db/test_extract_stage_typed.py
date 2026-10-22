"""The `extract` stage with observations, medication statements, and time (ADR-0017), through the
real worker and a scripted model standing in for the provider.

The note below is invented. It has a collection line in its own paragraph above the results, a
medication list, and a relative time, so the cases that matter can be tested on real parsed text.
"""

from datetime import date
from decimal import Decimal

from medatlas.ai.service import prompt_service
from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import version_source_service
from medatlas.extraction.service.prompt import EXTRACT_FACTS_V2
from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import (
    ConditionContent,
    ConditionToRecord,
    Fact,
    LocatedSpan,
    MedicationContent,
    ObservationContent,
)
from medatlas.platform.db import Connection, Database
from medatlas.processing.service import run_service
from tests.db.extraction_helpers import (
    extract_runs,
    extract_runs_of_version,
    facts_of,
    parsed_document,
    queue_extraction,
    run_extract,
)
from tests.db.helpers import new_extract_run
from tests.extraction_support import (
    MODEL,
    ScriptedModel,
    always,
    medication_proposal,
    observation_proposal,
    proposal,
    reply,
    time_proposal,
)

NOTE = (
    "Collected: 2024-03-04 08:15.\n\n"
    "Haemoglobin 118 g/L 120 - 155 Low\nSodium 136 mmol/L\n\n"
    "Metformin 500 mg orally twice daily (resumed). Ramipril 5 mg once daily.\n\n"
    "Seen two weeks ago for a cough."
)

HAEMOGLOBIN = observation_proposal(
    "p2",
    "Haemoglobin 118 g/L 120 - 155 Low",
    "Haemoglobin",
    "118",
    unit="g/L",
    reference_range="120 - 155",
    flag="Low",
    time=time_proposal("p1", "Collected: 2024-03-04 08:15", "2024-03-04 08:15"),
)
SODIUM = observation_proposal("p2", "Sodium 136 mmol/L", "Sodium", "136", unit="mmol/L")
METFORMIN = medication_proposal(
    "p3",
    "Metformin 500 mg orally twice daily (resumed)",
    "Metformin",
    dose="500 mg",
    route="orally",
    frequency="twice daily",
    status="taking",
    status_words="resumed",
    time=time_proposal("p4", "Seen two weeks ago", "two weeks ago"),
)
RAMIPRIL = medication_proposal(
    "p3", "Ramipril 5 mg once daily", "Ramipril", dose="5 mg", frequency="once daily"
)
COUGH = proposal("p4", "cough")
EVERYTHING = reply(COUGH, observations=(HAEMOGLOBIN, SODIUM), medications=(METFORMIN, RAMIPRIL))


def _by_name(facts: list[Fact]) -> dict[str, Fact]:
    named: dict[str, Fact] = {}
    for fact in facts:
        content = fact.content
        if isinstance(content, ConditionContent):
            named[content.condition_text] = fact
        elif isinstance(content, ObservationContent):
            named[content.name] = fact
        elif isinstance(content, MedicationContent):
            named[content.substance] = fact
    return named


def _rejection_codes(db: Database) -> list[tuple[int, str, str]]:
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT proposal_index, layer, reason_code FROM ai_invocation_rejection "
            "ORDER BY proposal_index"
        ).fetchall()
    return [(r["proposal_index"], r["layer"], r["reason_code"]) for r in rows]


def _count(db: Database, table: str, where: str = "true") -> int:
    with db.transaction() as conn:
        row = conn.execute(f"SELECT count(*) AS n FROM {table} WHERE {where}").fetchone()  # noqa: S608
    assert row is not None
    n: int = row["n"]
    return n


# --- what is stored -----------------------------------------------------------------------------


def test_a_run_stores_all_three_kinds_with_their_time_and_provenance(
    db: Database, store: BlobStore
) -> None:
    document = parsed_document(db, store, NOTE)
    queued = queue_extraction(db, document)
    run_extract(db, always(EVERYTHING))

    (run,) = extract_runs(db, document)
    assert (run.status, run.error_code) == ("succeeded", None)
    assert (run.component_name, run.component_version) == ("extract_facts", "2")
    assert (run.proposals_accepted, run.proposals_corroborated, run.proposals_rejected) == (5, 0, 0)

    facts = facts_of(db, document)
    assert sorted(f.fact_type for f in facts) == [
        "condition",
        "medication_statement",
        "medication_statement",
        "observation",
        "observation",
    ]
    for fact in facts:
        assert (fact.origin, fact.verification_state) == ("ai_extracted", "unverified")
        assert fact.producer.run_id == queued.id

    named = _by_name(facts)
    assert named["cough"].temporal is None  # a condition is never assessed for time in M5b
    haemoglobin = named["Haemoglobin"]
    assert haemoglobin.content == ObservationContent(
        name="Haemoglobin",
        value_text="118",
        value_numeric=Decimal("118"),
        unit="g/L",
        reference_range="120 - 155",
        flag="Low",
    )
    assert haemoglobin.temporal is not None
    assert (haemoglobin.temporal.basis, haemoglobin.temporal.phrase) == (
        "stated_date",
        "2024-03-04 08:15",
    )
    assert (haemoglobin.temporal.start, haemoglobin.temporal.precision) == (
        date(2024, 3, 4),
        "day",
    )
    context = [e for e in haemoglobin.evidence if e.role == "context"]
    assert [e.quote for e in context] == ["Collected: 2024-03-04 08:15"]
    assert context[0].segment_path == "p1"  # the time is in another paragraph than the value
    assert [e.segment_path for e in haemoglobin.evidence if e.role == "supports"] == ["p2"]
    sodium = named["Sodium"].temporal
    assert sodium is not None
    assert (sodium.basis, sodium.phrase, sodium.start) == ("not_stated", None, None)


def test_a_status_is_stored_only_where_the_note_states_one(db: Database, store: BlobStore) -> None:
    document = parsed_document(db, store, NOTE)
    queue_extraction(db, document)
    run_extract(db, always(EVERYTHING))
    named = _by_name(facts_of(db, document))
    metformin, ramipril = named["Metformin"].content, named["Ramipril"].content
    assert isinstance(metformin, MedicationContent)
    assert isinstance(ramipril, MedicationContent)
    assert (metformin.status, metformin.status_text) == ("taking", "resumed")
    assert (ramipril.status, ramipril.status_text) == (None, None)  # listed, not stated: no status


# --- the recorded document date is the only anchor ----------------------------------------------


def test_without_a_recorded_document_date_a_relative_time_is_kept_and_not_resolved(
    db: Database, store: BlobStore
) -> None:
    document = parsed_document(db, store, NOTE)  # no document date recorded
    queue_extraction(db, document)
    run_extract(db, always(EVERYTHING))
    temporal = _by_name(facts_of(db, document))["Metformin"].temporal
    assert temporal is not None
    assert (temporal.basis, temporal.phrase) == ("unresolved", "two weeks ago")
    assert (temporal.start, temporal.end, temporal.precision) == (None, None, None)
    assert (temporal.anchor_start, temporal.anchor_precision) == (None, None)


def test_with_a_recorded_document_date_a_relative_time_is_resolved_and_names_it(
    db: Database, store: BlobStore
) -> None:
    document = parsed_document(db, store, NOTE, document_date=("2024-03-18", "day"))
    queue_extraction(db, document)
    run_extract(db, always(EVERYTHING))
    temporal = _by_name(facts_of(db, document))["Metformin"].temporal
    assert temporal is not None
    assert temporal.basis == "relative_to_document_date"
    assert (temporal.start, temporal.end, temporal.precision) == (
        date(2024, 3, 4),
        date(2024, 3, 10),
        "day",
    )
    assert (temporal.anchor_start, temporal.anchor_precision) == (date(2024, 3, 18), "day")
    assert temporal.resolver_version == "1"


def test_a_stated_date_does_not_use_the_recorded_document_date(
    db: Database, store: BlobStore
) -> None:
    document = parsed_document(db, store, NOTE, document_date=("2024-03-18", "day"))
    queue_extraction(db, document)
    run_extract(db, always(EVERYTHING))
    temporal = _by_name(facts_of(db, document))["Haemoglobin"].temporal
    assert temporal is not None
    assert (temporal.basis, temporal.start) == ("stated_date", date(2024, 3, 4))
    assert (temporal.anchor_start, temporal.anchor_precision) == (None, None)


def test_a_document_date_too_coarse_for_the_words_leaves_the_time_unresolved(
    db: Database, store: BlobStore
) -> None:
    document = parsed_document(db, store, NOTE, document_date=("2024-03", "month"))
    queue_extraction(db, document)
    run_extract(db, always(EVERYTHING))
    temporal = _by_name(facts_of(db, document))["Metformin"].temporal
    assert temporal is not None
    assert temporal.basis == "unresolved"


def test_nothing_defaults_to_the_upload_time_or_today(db: Database, store: BlobStore) -> None:
    """A note whose only time is relative, with no recorded date, has no date anywhere."""
    document = parsed_document(db, store, NOTE)
    queue_extraction(db, document)
    run_extract(db, always(EVERYTHING))
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT basis, start_date, end_date, anchor_date FROM fact_temporal "
            "WHERE basis IN ('unresolved', 'not_stated')"
        ).fetchall()
    assert rows
    assert all(
        (r["start_date"], r["end_date"], r["anchor_date"]) == (None, None, None) for r in rows
    )


# --- rejection is per proposal, in codes --------------------------------------------------------


def test_a_time_that_is_not_in_the_note_rejects_that_proposal_and_only_that_one(
    db: Database, store: BlobStore
) -> None:
    fabricated = observation_proposal(
        "p2",
        "Haemoglobin 118 g/L 120 - 155 Low",
        "Haemoglobin",
        "118",
        unit="g/L",
        time=time_proposal("p1", "Collected: 2025-12-25", "2025-12-25"),
    )
    document = parsed_document(db, store, NOTE)
    queue_extraction(db, document)
    run_extract(db, always(reply(COUGH, observations=(fabricated, SODIUM))))

    (run,) = extract_runs(db, document)
    assert (run.status, run.proposals_accepted, run.proposals_rejected) == ("succeeded", 2, 1)
    assert sorted(_by_name(facts_of(db, document))) == ["Sodium", "cough"]
    assert _rejection_codes(db) == [(1, "evidence", "time_quote_not_found")]


def test_an_unsupported_dose_or_status_never_becomes_a_fact(db: Database, store: BlobStore) -> None:
    invented_dose = medication_proposal(
        "p3", "Ramipril 5 mg once daily", "Ramipril", dose="10 mg", frequency="once daily"
    )
    invented_status = medication_proposal(
        "p3",
        "Ramipril 5 mg once daily",
        "Ramipril",
        dose="5 mg",
        status="stopped",
        status_words="discontinued",
    )
    document = parsed_document(db, store, NOTE)
    queue_extraction(db, document)
    run_extract(db, always(reply(medications=(invented_dose, invented_status, RAMIPRIL))))
    assert sorted(_by_name(facts_of(db, document))) == ["Ramipril"]
    assert [(i, c) for i, _, c in _rejection_codes(db)] == [
        (0, "dose_not_in_quote"),
        (1, "status_not_in_quote"),
    ]


def test_a_reply_missing_a_kind_fails_the_schema_and_stores_nothing(
    db: Database, store: BlobStore
) -> None:
    document = parsed_document(db, store, NOTE)
    queue_extraction(db, document)
    no_medications = '{"conditions": [], "observations": []}'
    run_extract(db, always(no_medications), max_attempts=1)
    (run,) = extract_runs(db, document)
    assert (run.status, run.error_code) == ("failed", "model_output_invalid")
    for table in ("fact", "fact_temporal", "source_span", "evidence_link"):
        assert _count(db, table) == 0, table


def test_a_run_that_fails_after_some_groups_stores_no_fact_of_any_kind(
    db: Database, store: BlobStore
) -> None:
    long_note = "\n\n".join(f"Sodium {n} mmol/L" for n in range(1, 400))
    document = parsed_document(db, store, long_note)
    queue_extraction(db, document)
    answers = iter(
        [reply(observations=(observation_proposal("p1", "Sodium 1 mmol/L", "Sodium", "1"),))]
    )

    def respond(request):  # type: ignore[no-untyped-def]
        return next(answers, "not json")

    run_extract(db, ScriptedModel(respond), max_attempts=1)
    (run,) = extract_runs(db, document)
    assert run.status == "failed"
    assert _count(db, "fact") == 0
    assert _count(db, "fact_observation") == 0


# --- identity and re-extraction -----------------------------------------------------------------


def test_extracting_again_with_another_model_corroborates_and_adds_no_time(
    db: Database, store: BlobStore
) -> None:
    document = parsed_document(db, store, NOTE, document_date=("2024-03-18", "day"))
    queue_extraction(db, document)
    run_extract(db, always(EVERYTHING))
    queue_extraction(db, document, model="scripted-model-2")
    run_extract(
        db, ScriptedModel(lambda r: EVERYTHING, model="scripted-model-2"), model="scripted-model-2"
    )

    first, second = extract_runs(db, document)
    assert (second.status, second.proposals_accepted, second.proposals_corroborated) == (
        "succeeded",
        5,
        5,
    )
    assert _count(db, "fact") == 5
    assert _count(db, "fact_temporal") == 4  # the two observations and the two medications
    assert _count(db, "evidence_link", "role = 'context'") == 2  # only the first run's two times
    assert _count(db, "evidence_link", "role = 'supports'") == 10  # five facts, two runs
    assert first.id != second.id


def test_the_same_result_on_two_collection_dates_is_two_facts(
    db: Database, store: BlobStore
) -> None:
    note = (
        "Collected 2024-03-04.\n\nCreatinine 92 umol/L high\n\n"
        "Collected 2024-03-18.\n\nCreatinine 92 umol/L high"
    )
    document = parsed_document(db, store, note)
    queue_extraction(db, document)
    run_extract(
        db,
        always(
            reply(
                observations=(
                    observation_proposal(
                        "p2",
                        "Creatinine 92 umol/L high",
                        "Creatinine",
                        "92",
                        unit="umol/L",
                        time=time_proposal("p1", "Collected 2024-03-04", "2024-03-04"),
                    ),
                    observation_proposal(
                        "p4",
                        "Creatinine 92 umol/L high",
                        "Creatinine",
                        "92",
                        unit="umol/L",
                        time=time_proposal("p3", "Collected 2024-03-18", "2024-03-18"),
                    ),
                )
            )
        ),
    )
    facts = facts_of(db, document)
    assert len(facts) == 2
    assert sorted(f.temporal.start for f in facts if f.temporal and f.temporal.start) == [
        date(2024, 3, 4),
        date(2024, 3, 18),
    ]


# --- an M5a database ----------------------------------------------------------------------------


def test_extracting_a_version_that_m5a_extracted_corroborates_its_conditions(
    db: Database, store: BlobStore, conn: Connection
) -> None:
    """The conditions M5a stored are found again and not duplicated; the new kinds are added."""
    text = "Haemoglobin 118 g/L was low. The patient has a cough."
    document = parsed_document(db, store, text)
    version_id = document.latest_version.id
    source = version_source_service.get_version_source(db, version_id)
    assert source.latest_parse is not None
    assert source.subject_id is not None
    (segment,) = version_source_service.read_parse_segments(db, source.latest_parse.id)

    # What an M5a extraction left behind: a succeeded run of the old component, and its condition.
    prompt = prompt_service.register_prompt(db, EXTRACT_FACTS_V2)  # any stored prompt version
    old_run = new_extract_run(
        conn,
        version_id,
        source.latest_parse.id,
        prompt.id,
        status="succeeded",
        provider="fake",
        model=MODEL,
        proposals_accepted=1,
        proposals_corroborated=0,
        proposals_rejected=0,
    )
    cough_at = text.index("cough")
    with db.transaction() as tx:
        fact_service.record_extracted_facts(
            tx,
            subject_id=source.subject_id,
            document_version_id=version_id,
            run_id=old_run,
            facts=[
                ConditionToRecord(
                    condition_text="cough",
                    polarity="affirmed",
                    experiencer="subject",
                    modality="actual",
                    certainty="stated",
                    span=LocatedSpan(segment.id, cough_at, cough_at + 5, "cough"),
                )
            ],
        )

    queued = queue_extraction(db, document)
    assert queued.id != old_run  # a new component: a new run beside the old one
    answer = reply(
        proposal("p1", "cough"),
        observations=(
            observation_proposal(
                "p1", "Haemoglobin 118 g/L was low", "Haemoglobin", "118", unit="g/L"
            ),
        ),
    )
    run_extract(db, always(answer))

    facts = facts_of(db, document)
    assert sorted(f.fact_type for f in facts) == ["condition", "observation"]
    condition = next(f for f in facts if f.fact_type == "condition")
    assert condition.producer.run_id == old_run  # the same fact, still produced by the old run
    assert {e.processing_run_id for e in condition.evidence} == {old_run, queued.id}
    runs = extract_runs_of_version(db, version_id)
    assert {(r.component_name, r.status) for r in runs} == {
        ("extract_conditions", "succeeded"),
        ("extract_facts", "succeeded"),
    }
    new = next(r for r in runs if r.component_name == "extract_facts")
    assert (new.proposals_accepted, new.proposals_corroborated) == (2, 1)


def test_a_run_queued_under_the_old_component_fails_cleanly_and_asks_no_model(
    db: Database, store: BlobStore
) -> None:
    """A run queued by M5a code and not yet started cannot run as M5b: it is asked for again."""
    document = parsed_document(db, store, NOTE)
    parse = version_source_service.get_version_source(db, document.latest_version.id).latest_parse
    assert parse is not None
    prompt = prompt_service.register_prompt(db, EXTRACT_FACTS_V2)
    with db.transaction() as tx:
        run_service.enqueue(
            tx,
            stage="extract",
            document_version_id=document.latest_version.id,
            component_name="extract_conditions",
            component_version="1",
            parent_run_id=parse.id,
            prompt_version_id=prompt.id,
            provider="fake",
            model=MODEL,
        )
    model = always(EVERYTHING)
    run_extract(db, model)
    assert model.requests == []
    (run,) = extract_runs(db, document)
    assert (run.status, run.error_code) == ("failed", "component_unavailable")
    assert facts_of(db, document) == []
