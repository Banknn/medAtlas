"""A reviewer verifies, corrects, and rejects procedures and events as they do every other fact.

The rules are those of ADR-0018, unchanged: a correction is a new revision with the whole content
of the fact's own kind, the original stays as revision 1, the time is not corrected, and the review
queue says why a fact deserves a closer look. These tests run them for the two kinds M8 adds.
"""

from datetime import date

import pytest

from medatlas.document.client.blob_store import BlobStore
from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import (
    ConditionRevisionContent,
    EventContent,
    EventRevisionContent,
    Fact,
    ProcedureContent,
    ProcedureRevisionContent,
)
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.verification.service import verification_service
from medatlas.verification.type.verification import DecisionRequest
from tests.db.extraction_helpers import facts_of, parsed_document, queue_extraction, run_extract
from tests.extraction_support import (
    always,
    event_proposal,
    procedure_proposal,
    reply,
    time_proposal,
)

NOTE = (
    "Admitted: 2024-03-04.\n\n"
    "Appendectomy in 1989. Possible repeat endoscopy in two weeks. "
    "Seen at clinic, date unclear, last spring."
)
ADMITTED = event_proposal(
    "p1", "Admitted: 2024-03-04", "Admitted", time=time_proposal("p1", "2024-03-04")
)
SEEN = event_proposal(
    "p2",
    "Seen at clinic, date unclear, last spring",
    "Seen at clinic",
    certainty="hedged",
    time=time_proposal("p2", "last spring"),
)
APPENDECTOMY = procedure_proposal(
    "p2", "Appendectomy in 1989", "Appendectomy", time=time_proposal("p2", "in 1989")
)
ENDOSCOPY = procedure_proposal(
    "p2",
    "Possible repeat endoscopy in two weeks",
    "repeat endoscopy",
    modality="planned",
    certainty="hedged",
    time=time_proposal("p2", "in two weeks"),
)


def _extracted(db: Database, store: BlobStore) -> dict[str, Fact]:
    document = parsed_document(db, store, NOTE, document_date=("2024-03-18", "day"))
    queue_extraction(db, document)
    run_extract(db, always(reply(procedures=(APPENDECTOMY, ENDOSCOPY), events=(ADMITTED, SEEN))))
    named: dict[str, Fact] = {}
    for fact in facts_of(db, document):
        content = fact.content
        assert isinstance(content, ProcedureContent | EventContent)
        text = (
            content.procedure_text if isinstance(content, ProcedureContent) else content.event_text
        )
        named[text] = fact
    return named


def test_a_procedure_is_corrected_as_a_new_revision_and_the_original_stays(
    db: Database, store: BlobStore
) -> None:
    fact = _extracted(db, store)["Appendectomy"]
    correction = ProcedureRevisionContent(
        fact_type="procedure",
        procedure_text="Appendicectomy",
        polarity="affirmed",
        experiencer="subject",
        modality="historical",
        certainty="stated",
    )
    outcome = verification_service.decide(
        db,
        get_actor(),
        fact.id,
        DecisionRequest(decision="correct", reason="spelling and past", correction=correction),
    )
    assert outcome.fact.verification_state == "corrected"
    assert outcome.fact.revision_number == 2
    assert outcome.fact.content == ProcedureContent(procedure_text="Appendicectomy")
    assert outcome.fact.modality == "historical"

    history = verification_service.history(db, fact.id)
    first, second = (r.content for r in history.revisions)
    assert isinstance(first, ProcedureRevisionContent)
    assert first.procedure_text == "Appendectomy"  # the model's original, as extracted
    assert first.modality == "actual"
    assert isinstance(second, ProcedureRevisionContent)
    assert second.procedure_text == "Appendicectomy"
    assert history.revisions[0].created_by_run_id is not None
    assert history.revisions[1].created_by_user_id is not None


def test_a_corrected_fact_keeps_the_time_of_the_extraction_and_its_evidence(
    db: Database, store: BlobStore
) -> None:
    fact = _extracted(db, store)["Admitted"]
    outcome = verification_service.decide(
        db,
        get_actor(),
        fact.id,
        DecisionRequest(
            decision="correct",
            reason="the note says admission",
            correction=EventRevisionContent(
                fact_type="event",
                event_text="Admission",
                polarity="affirmed",
                experiencer="subject",
                modality="actual",
                certainty="stated",
            ),
        ),
    )
    assert outcome.fact.content == EventContent(event_text="Admission")
    # A time is not corrected (ADR-0018 D3): the fact reads the time of the revision that has one.
    assert outcome.fact.temporal == fact.temporal
    assert outcome.fact.temporal is not None
    assert outcome.fact.temporal.start == date(2024, 3, 4)
    assert [e.quote for e in outcome.fact.evidence] == [e.quote for e in fact.evidence]


def test_a_correction_for_another_kind_of_fact_is_refused(db: Database, store: BlobStore) -> None:
    fact = _extracted(db, store)["Appendectomy"]
    wrong_kind = ConditionRevisionContent(
        fact_type="condition",
        condition_text="appendicitis",
        polarity="affirmed",
        experiencer="subject",
        modality="actual",
        certainty="stated",
    )
    with pytest.raises(AppError) as refused:
        verification_service.decide(
            db,
            get_actor(),
            fact.id,
            DecisionRequest(decision="correct", reason="wrong kind", correction=wrong_kind),
        )
    assert refused.value.code == "correction_type_mismatch"
    assert fact_service.get_fact(db, fact.id).verification_state == "unverified"


def test_a_correction_that_changes_nothing_is_refused(db: Database, store: BlobStore) -> None:
    fact = _extracted(db, store)["Admitted"]
    same = EventRevisionContent(
        fact_type="event",
        event_text="Admitted",
        polarity=fact.polarity,
        experiencer=fact.experiencer,
        modality=fact.modality,
        certainty=fact.certainty,
    )
    with pytest.raises(AppError) as refused:
        verification_service.decide(
            db,
            get_actor(),
            fact.id,
            DecisionRequest(decision="correct", reason="no change", correction=same),
        )
    assert refused.value.code == "correction_unchanged"


def test_a_procedure_or_event_can_be_rejected_and_reopened(db: Database, store: BlobStore) -> None:
    fact = _extracted(db, store)["Seen at clinic"]
    rejected = verification_service.decide(
        db, get_actor(), fact.id, DecisionRequest(decision="reject", reason="not an event")
    )
    assert rejected.fact.verification_state == "rejected"
    reopened = verification_service.decide(
        db,
        get_actor(),
        fact.id,
        DecisionRequest(decision="reopen", expected_decision_number=1),
    )
    assert reopened.fact.verification_state == "unverified"
    assert [d.decision for d in verification_service.history(db, fact.id).decisions] == [
        "reject",
        "reopen",
    ]


def test_the_review_queue_says_why_a_procedure_or_event_deserves_a_closer_look(
    db: Database, store: BlobStore
) -> None:
    facts = _extracted(db, store)
    page = fact_service.list_for_review(
        db, state="unverified", fact_type=None, limit=50, cursor=None
    )
    reasons = {item.fact.id: item.reasons for item in page.items}
    assert reasons[facts["Admitted"].id] == ()
    assert reasons[facts["Appendectomy"].id] == ()
    assert set(reasons[facts["repeat endoscopy"].id]) == {"certainty_hedged", "time_unresolved"}
    assert set(reasons[facts["Seen at clinic"].id]) == {"certainty_hedged", "time_unresolved"}
    # Those with a reason come first; the rest follow in extraction order.
    ordered = [item.fact.id for item in page.items]
    assert set(ordered[:2]) == {facts["repeat endoscopy"].id, facts["Seen at clinic"].id}


def test_the_review_queue_can_be_limited_to_one_of_the_new_kinds(
    db: Database, store: BlobStore
) -> None:
    _extracted(db, store)
    events = fact_service.list_for_review(
        db, state="unverified", fact_type="event", limit=50, cursor=None
    )
    procedures = fact_service.list_for_review(
        db, state="unverified", fact_type="procedure", limit=50, cursor=None
    )
    assert {i.fact.fact_type for i in events.items} == {"event"}
    assert len(events.items) == 2
    assert {i.fact.fact_type for i in procedures.items} == {"procedure"}
    assert len(procedures.items) == 2
