"""A populated database for the provenance and integrity tests, built with the real pipeline.

One note is parsed and extracted by the real worker (a scripted model stands in for the provider),
so every record the checks look at was written by the code that writes it in production: spans,
evidence, runs, model calls, facts of all five kinds. People then decide about some of the facts
(verify, correct, reject, reopen), and a second extraction by another model corroborates every fact.
`tamper` then breaks one thing the way a restore with triggers off or a superuser's edit could.
"""

from dataclasses import dataclass
from uuid import UUID

import psycopg
from psycopg.rows import DictRow

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.type.document import Document
from medatlas.fact.type.fact import Fact, ObservationRevisionContent
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.processing.type.run import ProcessingRun
from medatlas.verification.service import verification_service
from medatlas.verification.type.verification import DecisionRequest
from tests.db.extraction_helpers import (
    extract_runs,
    facts_of,
    parsed_document,
    queue_extraction,
    run_extract,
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

NOTE = (
    "Admitted: 2024-03-04.\n\n"
    "Type 2 diabetes mellitus is known. Haemoglobin 118 g/L on 2024-03-04. "
    "Metformin 500 mg twice daily.\n\n"
    "Appendectomy in 1989."
)
FIVE_KINDS = reply(
    proposal("p2", "Type 2 diabetes mellitus"),
    observations=(
        observation_proposal(
            "p2",
            "Haemoglobin 118 g/L",
            "Haemoglobin",
            "118",
            unit="g/L",
            time=time_proposal("p2", "on 2024-03-04", "2024-03-04"),
        ),
    ),
    medications=(
        medication_proposal("p2", "Metformin 500 mg twice daily", "Metformin", dose="500 mg"),
    ),
    procedures=(
        procedure_proposal(
            "p3", "Appendectomy in 1989", "Appendectomy", time=time_proposal("p3", "in 1989")
        ),
    ),
    events=(
        event_proposal(
            "p1", "Admitted: 2024-03-04", "Admitted", time=time_proposal("p1", "2024-03-04")
        ),
    ),
)
# Words that must never appear in an integrity report or in a provenance view's call records.
SENTINEL_WORDS = ("diabetes", "Haemoglobin", "Metformin", "Appendectomy", "Admitted")
OTHER_MODEL = "scripted-model-2"


@dataclass(frozen=True)
class Populated:
    document: Document
    facts: dict[str, Fact]  # by fact type, as first extracted
    producer_run: ProcessingRun
    corroborating_run: ProcessingRun


def populate(
    db: Database, store: BlobStore, *, decide: bool = True, corroborate: bool = True
) -> Populated:
    """Parse and extract the note, optionally decide about facts, optionally extract again."""
    document = parsed_document(db, store, NOTE, document_date=("2024-03-18", "day"))
    queue_extraction(db, document)
    run_extract(db, always(FIVE_KINDS))
    facts = {str(fact.fact_type): fact for fact in facts_of(db, document)}
    assert sorted(facts) == [
        "condition",
        "event",
        "medication_statement",
        "observation",
        "procedure",
    ]
    if decide:
        actor = get_actor()
        verification_service.decide(
            db, actor, facts["condition"].id, DecisionRequest(decision="verify")
        )
        verification_service.decide(
            db,
            actor,
            facts["observation"].id,
            DecisionRequest(
                decision="correct",
                reason="The report calls it Hb",
                correction=ObservationRevisionContent(
                    fact_type="observation",
                    name="Hb",
                    value_text="118",
                    unit="g/L",
                    polarity="affirmed",
                    experiencer="subject",
                    modality="actual",
                    certainty="stated",
                ),
            ),
        )
        verification_service.decide(
            db,
            actor,
            facts["medication_statement"].id,
            DecisionRequest(decision="reject", reason="Not this subject's"),
        )
        verification_service.decide(
            db, actor, facts["event"].id, DecisionRequest(decision="verify")
        )
        verification_service.decide(
            db,
            actor,
            facts["event"].id,
            DecisionRequest(decision="reopen", expected_decision_number=1),
        )
    if corroborate:
        queue_extraction(db, document, model=OTHER_MODEL)
        run_extract(db, always(FIVE_KINDS), model=OTHER_MODEL)
    runs = extract_runs(db, document)
    return Populated(
        document=document,
        facts=facts,
        producer_run=runs[0],
        corroborating_run=runs[-1],
    )


def tamper(conn: psycopg.Connection[DictRow], sql: str, *params: object) -> None:
    """Run one statement with the database's triggers and foreign keys switched off for the session.

    This is what a restore made with triggers disabled, or a superuser's direct edit, can do:
    it gets past the rules the database normally holds. CHECK constraints still apply, so the
    statement must keep them true. It needs a superuser, which the test cluster's role is.
    """
    row = conn.execute("SHOW is_superuser").fetchone()
    assert row is not None
    assert row["is_superuser"] == "on", "tampering needs a superuser test role"
    conn.execute("SET session_replication_role = replica")
    try:
        conn.execute(sql, params)
    finally:
        conn.execute("SET session_replication_role = DEFAULT")


def an_id(conn: psycopg.Connection[DictRow], sql: str, *params: object) -> UUID:
    """The `id` column of the first row of a query."""
    row = conn.execute(sql, params).fetchone()
    assert row is not None, sql
    return UUID(str(row["id"]))
