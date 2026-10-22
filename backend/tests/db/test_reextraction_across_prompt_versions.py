"""Extracting a version again under prompt v2 (M8, ADR-0021 D6) must not disturb what is stored.

A version extracted under `extract_facts` v1 (component "1", M5b) and then extracted again under
v2 (component "2") is a new run beside the old one. What the model gives again that is the same
proposal corroborates the fact that exists (no new fact, no new revision, no decision touched); the
two kinds v1 did not know are new facts. These tests build the "before" state with the v1 shape of a
reply, record it under a run of component "1", have people decide about it, and then run the real v2
stage.
"""

from datetime import date
from uuid import UUID

from medatlas.ai.service import prompt_service
from medatlas.ai.type.prompt import PromptDefinition
from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import version_source_service
from medatlas.document.type.document import Document
from medatlas.extraction.service.pipeline import run_pipeline
from medatlas.extraction.type.extraction import FactExtraction
from medatlas.extraction.type.temporal import Anchor
from medatlas.fact.service import fact_service
from medatlas.fact.service.proposal_key import fact_key
from medatlas.fact.type.fact import (
    Fact,
    ObservationContent,
    ObservationRevisionContent,
    ProcedureContent,
)
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.processing.service import run_service
from medatlas.verification.service import verification_service
from medatlas.verification.type.verification import DecisionRequest
from tests.db.extraction_helpers import (
    extract_runs,
    parsed_document,
    queue_extraction,
    run_extract,
)
from tests.db.helpers import new_extract_run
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
CONDITION = proposal("p2", "Type 2 diabetes mellitus")
HAEMOGLOBIN = observation_proposal(
    "p2",
    "Haemoglobin 118 g/L",
    "Haemoglobin",
    "118",
    unit="g/L",
    time=time_proposal("p2", "on 2024-03-04", "2024-03-04"),
)
METFORMIN = medication_proposal("p2", "Metformin 500 mg twice daily", "Metformin", dose="500 mg")
APPENDECTOMY = procedure_proposal(
    "p3", "Appendectomy in 1989", "Appendectomy", time=time_proposal("p3", "in 1989")
)
ADMITTED = event_proposal(
    "p1", "Admitted: 2024-03-04", "Admitted", time=time_proposal("p1", "2024-03-04")
)

THREE_KINDS = reply(CONDITION, observations=(HAEMOGLOBIN,), medications=(METFORMIN,))
FIVE_KINDS = reply(
    CONDITION,
    observations=(HAEMOGLOBIN,),
    medications=(METFORMIN,),
    procedures=(APPENDECTOMY,),
    events=(ADMITTED,),
)


def _facts(db: Database, document: Document) -> list[Fact]:
    page = fact_service.list_facts_for_version(
        db, document.id, document.latest_version.id, limit=100, cursor=None, include_rejected=True
    )
    return page.items


def _extracted_under_v1(db: Database, store: BlobStore) -> Document:
    """A version whose three older facts were found by a run of component "1" (as M5b did)."""
    document = parsed_document(db, store, NOTE, document_date=("2024-03-18", "day"))
    version_id = document.latest_version.id
    source = version_source_service.get_version_source(db, version_id)
    assert source.subject_id is not None
    assert source.latest_parse is not None
    segments = version_source_service.read_parse_segments(db, source.latest_parse.id)
    found = run_pipeline(
        db,
        always(THREE_KINDS),
        subject_id=source.subject_id,
        segments=segments,
        run_id=None,
        anchor=Anchor(date(2024, 3, 18), "day"),
    )
    assert len(found.facts) == 3
    old_prompt = prompt_service.register_prompt(
        db,
        PromptDefinition(
            name="extract_facts",
            version=1,
            template="The earlier prompt. $note",
            output_model=FactExtraction,
        ),
    )
    with db.transaction() as conn:
        v1_run: UUID = new_extract_run(
            conn,
            version_id,
            source.latest_parse.id,
            old_prompt.id,
            status="succeeded",
            component_name="extract_facts",
            component_version="1",
            proposals_accepted=3,
            proposals_corroborated=0,
            proposals_rejected=0,
        )
        fact_service.record_extracted_facts(
            conn,
            subject_id=source.subject_id,
            document_version_id=version_id,
            run_id=v1_run,
            facts=found.facts,
        )
    return document


def _decide_about_the_three(db: Database, facts: list[Fact]) -> None:
    by_kind = {fact.fact_type: fact for fact in facts}
    actor = get_actor()
    verification_service.decide(
        db, actor, by_kind["condition"].id, DecisionRequest(decision="verify")
    )
    verification_service.decide(
        db,
        actor,
        by_kind["observation"].id,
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
        by_kind["medication_statement"].id,
        DecisionRequest(decision="reject", reason="Not this subject's"),
    )


def test_a_version_extracted_under_v1_and_asked_for_again_under_v2_is_a_new_run(
    db: Database, store: BlobStore
) -> None:
    document = _extracted_under_v1(db, store)
    queued = queue_extraction(db, document)
    runs = extract_runs(db, document)
    assert [r.component_version for r in runs] == ["1", "2"]
    assert queued.component_version == "2"
    # Asking again under v2 is the same work, not a third run.
    again = queue_extraction(db, document)
    assert again.id == queued.id


def test_the_older_facts_are_corroborated_and_no_decision_or_revision_is_touched(
    db: Database, store: BlobStore
) -> None:
    document = _extracted_under_v1(db, store)
    before = _facts(db, document)
    _decide_about_the_three(db, before)
    decided = {f.id: f for f in _facts(db, document)}
    histories = {fact_id: verification_service.history(db, fact_id) for fact_id in decided}

    queue_extraction(db, document)
    run_extract(db, always(FIVE_KINDS))

    new_run = extract_runs(db, document)[-1]
    assert (new_run.component_version, new_run.status) == ("2", "succeeded")
    assert (new_run.proposals_accepted, new_run.proposals_corroborated) == (5, 3)

    after = {f.id: f for f in _facts(db, document)}
    # Exactly two facts were added, the two kinds the earlier prompt did not know. None replaced.
    assert set(decided) < set(after)
    assert sorted(after[i].fact_type for i in set(after) - set(decided)) == ["event", "procedure"]
    for fact_id, was in decided.items():
        now = after[fact_id]
        assert (now.verification_state, now.revision_number, now.decision_number) == (
            was.verification_state,
            was.revision_number,
            was.decision_number,
        )
        assert now.content == was.content
        assert now.temporal == was.temporal
        assert now.producer.component_version == "1"  # still the fact the earlier run made
        # The new run is only more evidence, from the new run.
        assert len(now.evidence) > len(was.evidence)
        assert verification_service.history(db, fact_id) == histories[fact_id]

    # What a reviewer corrected keeps the reviewer's words, and what was rejected stays rejected.
    corrected = next(f for f in after.values() if f.fact_type == "observation")
    assert isinstance(corrected.content, ObservationContent)
    assert (corrected.content.name, corrected.revision_number) == ("Hb", 2)
    rejected = next(f for f in after.values() if f.fact_type == "medication_statement")
    assert rejected.verification_state == "rejected"
    assert isinstance(
        next(f for f in after.values() if f.fact_type == "procedure").content, ProcedureContent
    )


def test_the_keys_of_the_older_facts_are_what_the_current_code_computes_for_them(
    db: Database, store: BlobStore
) -> None:
    """Corroboration relies on this: a stored key and a recomputed one must be the same."""
    document = _extracted_under_v1(db, store)
    version_id = document.latest_version.id
    source = version_source_service.get_version_source(db, version_id)
    assert source.subject_id is not None
    assert source.latest_parse is not None
    segments = version_source_service.read_parse_segments(db, source.latest_parse.id)
    again = run_pipeline(
        db,
        always(THREE_KINDS),
        subject_id=source.subject_id,
        segments=segments,
        run_id=None,
        anchor=Anchor(date(2024, 3, 18), "day"),
    )
    with db.transaction() as conn:
        stored = {
            row["proposal_key"]
            for row in conn.execute(
                "SELECT proposal_key FROM fact WHERE subject_id = %s", (source.subject_id,)
            ).fetchall()
        }
    assert {fact_key(source.subject_id, version_id, fact) for fact in again.facts} == stored


def test_a_proposal_the_model_words_differently_is_a_new_fact_not_a_silent_edit(
    db: Database, store: BlobStore
) -> None:
    """The limit of corroboration, stated as a test: identity is the whole original proposal.

    If the v2 model reads the same sentence with another certainty, that is a different proposal
    and a new fact beside the old one (a reviewer sees both); nothing already stored is changed.
    """
    document = _extracted_under_v1(db, store)
    before = {f.id: f for f in _facts(db, document)}
    hedged = proposal("p2", "Type 2 diabetes mellitus", certainty="hedged")
    queue_extraction(db, document)
    run_extract(
        db,
        always(reply(hedged, observations=(HAEMOGLOBIN,), medications=(METFORMIN,))),
    )
    after = _facts(db, document)
    new = [f for f in after if f.id not in before]
    assert [(f.fact_type, f.certainty) for f in new] == [("condition", "hedged")]
    for fact_id, was in before.items():
        assert next(f for f in after if f.id == fact_id).content == was.content
    run = extract_runs(db, document)[-1]
    assert (run.proposals_accepted, run.proposals_corroborated) == (3, 2)
    assert run_service.get_run(db, run.id).status == "succeeded"
