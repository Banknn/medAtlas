"""A fact's provenance, assembled from what the modules store (M9, ADR-0022, D1 and D4).

The chain runs from the fact to the extraction runs that found its evidence and the model calls
they made. What must hold: every link is the stored one (not a guess); the run that created the fact
comes first and each other run lists the evidence it found; a call is listed only if it was given a
segment the fact cites, and the view says "could have produced it", never "produced it"; a record
of a call carries no payload, so a purged payload changes nothing but its state; and a fact in any
state, a rejected one included, can be read, while an unknown id is a 404.
"""

from datetime import timedelta
from uuid import uuid4

import psycopg
import pytest
from psycopg.rows import DictRow

from medatlas.ai.service import invocation_service
from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import document_service
from medatlas.fact.service import fact_service
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.provenance.service import provenance_service
from medatlas.provenance.type.provenance import FactProvenance
from tests.db.extraction_helpers import (
    extract_runs,
    facts_of,
    parsed_document,
    queue_extraction,
    run_extract,
)
from tests.db.provenance_helpers import FIVE_KINDS, NOTE, OTHER_MODEL, Populated, populate, tamper
from tests.extraction_support import MODEL, ScriptedModel


@pytest.fixture
def populated(db: Database, store: BlobStore) -> Populated:
    return populate(db, store)


def _provenance(db: Database, populated: Populated, fact_type: str) -> FactProvenance:
    return provenance_service.get_fact_provenance(db, populated.facts[fact_type].id)


def test_the_chain_of_every_kind_of_fact_names_its_document_runs_and_calls(
    db: Database, populated: Populated
) -> None:
    version = document_service.get_version(
        db, populated.document.id, populated.document.latest_version.id
    )
    for fact_type in populated.facts:
        provenance = _provenance(db, populated, fact_type)
        fact = provenance.entry.fact
        assert fact.id == populated.facts[fact_type].id

        document = provenance.document
        assert document.document_id == populated.document.id
        assert document.version_id == version.id
        assert (document.version_number, document.content_hash) == (1, version.content_hash)
        assert document.file_name == provenance.entry.context.file_name

        # The run that created the fact first, then the one by another model, which corroborated it.
        assert [run.run_id for run in provenance.runs] == [
            populated.producer_run.id,
            populated.corroborating_run.id,
        ]
        assert [run.is_producer for run in provenance.runs] == [True, False]
        for run in provenance.runs:
            assert (run.stage, run.status, run.component_name) == (
                "extract",
                "succeeded",
                "extract_facts",
            )
            assert (run.component_version, run.prompt_name, run.prompt_version) == (
                "2",
                "extract_facts",
                2,
            )
            assert run.model in {MODEL, OTHER_MODEL}
            assert run.parse is not None
            assert (run.parse.status, run.parse.run_id) == (
                "succeeded",
                next(e.parse_run_id for e in fact.evidence),
            )
            assert run.calls_total >= 1
            assert len(run.calls) >= 1
        assert provenance.runs[0].model == MODEL
        assert provenance.runs[1].model == OTHER_MODEL

        # Every link of the fact is listed under exactly the run that found it.
        listed = [evidence_id for run in provenance.runs for evidence_id in run.evidence_ids]
        assert sorted(map(str, listed)) == sorted(str(e.id) for e in fact.evidence)
        for run in provenance.runs:
            assert {e.processing_run_id for e in fact.evidence if e.id in run.evidence_ids} == {
                run.run_id
            }


def test_the_producing_run_lists_the_calls_that_were_given_the_cited_segment(
    db: Database, populated: Populated
) -> None:
    provenance = _provenance(db, populated, "condition")
    run = provenance.runs[0]
    recorded = {call.id: call for call in invocation_service.list_for_run(db, run.run_id)}
    assert run.calls_total == len(recorded)
    cited = {
        e.segment_id for e in provenance.entry.fact.evidence if e.processing_run_id == run.run_id
    }
    assert cited
    for call in run.calls:
        assert cited & set(recorded[call.id].input_ids)
        assert (call.outcome, call.attempt) == ("ok", 1)
        assert call.payload_state == "retained"
        assert call.latency_ms >= 0


def test_a_call_that_was_not_given_the_segment_is_not_listed(
    db: Database, populated: Populated, conn: psycopg.Connection[DictRow]
) -> None:
    tamper(
        conn,
        "UPDATE ai_invocation SET input_ids = %s WHERE processing_run_id = %s",
        [uuid4()],
        populated.producer_run.id,
    )
    run = _provenance(db, populated, "condition").runs[0]
    assert run.calls == ()
    assert run.calls_total >= 1  # the run still made its calls; none of them saw this quote


def test_a_retried_call_is_listed_with_its_failed_attempt(db: Database, store: BlobStore) -> None:
    answers = iter(["this is not json", FIVE_KINDS])
    model = ScriptedModel(lambda request: next(answers))
    document = parsed_document(db, store, NOTE, document_date=("2024-03-18", "day"))
    queue_extraction(db, document)
    run_extract(db, model)
    fact = facts_of(db, document)[0]
    run = provenance_service.get_fact_provenance(db, fact.id).runs[0]
    assert [(call.attempt, call.outcome) for call in run.calls] == [(1, "unparseable"), (2, "ok")]
    assert run.calls[0].retry_of_invocation_id is None
    assert run.calls[1].retry_of_invocation_id == run.calls[0].id


def test_decisions_and_revisions_are_the_stored_ones_in_order(
    db: Database, populated: Populated
) -> None:
    corrected = _provenance(db, populated, "observation").history
    assert [(r.revision_number, r.created_by_run_id is not None) for r in corrected.revisions] == [
        (1, True),
        (2, False),
    ]
    assert [(d.decision_number, d.decision, d.to_state) for d in corrected.decisions] == [
        (1, "correct", "corrected")
    ]
    reopened = _provenance(db, populated, "event").history
    assert [(d.decision, d.to_state) for d in reopened.decisions] == [
        ("verify", "verified"),
        ("reopen", "unverified"),
    ]
    untouched = _provenance(db, populated, "procedure").history
    assert untouched.decisions == []
    assert [r.revision_number for r in untouched.revisions] == [1]


def test_a_rejected_fact_can_be_read(db: Database, populated: Populated) -> None:
    provenance = _provenance(db, populated, "medication_statement")
    assert provenance.entry.fact.verification_state == "rejected"
    assert [d.decision for d in provenance.history.decisions] == ["reject"]
    assert len(provenance.runs) == 2


def test_an_unknown_fact_is_a_404(db: Database) -> None:
    with pytest.raises(AppError) as missing:
        provenance_service.get_fact_provenance(db, uuid4())
    assert (missing.value.code, missing.value.status_code) == ("fact_not_found", 404)


def test_a_purged_payload_changes_nothing_the_view_shows_but_the_state(
    db: Database, populated: Populated
) -> None:
    before = _provenance(db, populated, "condition")
    assert invocation_service.purge_payloads(db, older_than=timedelta(0)) > 0
    after = _provenance(db, populated, "condition")

    for was, now in zip(before.runs, after.runs, strict=True):
        assert [c.payload_state for c in was.calls] == ["retained"] * len(was.calls)
        assert [c.payload_state for c in now.calls] == ["purged"] * len(now.calls)
        assert [c.id for c in was.calls] == [c.id for c in now.calls]
        assert [(c.outcome, c.attempt, c.latency_ms) for c in was.calls] == [
            (c.outcome, c.attempt, c.latency_ms) for c in now.calls
        ]
    assert before.entry.fact == after.entry.fact
    assert before.history == after.history


def test_a_run_by_another_model_is_a_second_run_not_a_second_fact(
    db: Database, populated: Populated
) -> None:
    everything = fact_service.list_facts_for_version(
        db,
        populated.document.id,
        populated.document.latest_version.id,
        limit=100,
        cursor=None,
        include_rejected=True,
    )
    assert len(everything.items) == 5  # the second run found the same five, and made no new fact
    assert [r.model for r in extract_runs(db, populated.document)] == [MODEL, OTHER_MODEL]
