"""The `extract` stage with procedures and events (ADR-0021), through the real worker and a
scripted model standing in for the provider.

The note is invented. It has dated events, a procedure with a date in another paragraph, a
planned procedure, a declined one, and a relative time, so the cases that matter can be tested on
real parsed text.
"""

from datetime import date

from medatlas.document.client.blob_store import BlobStore
from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import EventContent, Fact, ProcedureContent
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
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
    procedure_proposal,
    proposal,
    reply,
    time_proposal,
)

NOTE = (
    "Admitted: 2024-03-04. Discharged: 2024-03-09.\n\n"
    "Chest radiograph on admission showed consolidation. Appendectomy in 1989.\n\n"
    "Repeat chest radiograph planned in six weeks. Biopsy declined by the patient.\n\n"
    "Seen in clinic two weeks ago for review."
)

ADMITTED = event_proposal(
    "p1", "Admitted: 2024-03-04", "Admitted", time=time_proposal("p1", "2024-03-04")
)
DISCHARGED = event_proposal(
    "p1", "Discharged: 2024-03-09", "Discharged", time=time_proposal("p1", "2024-03-09")
)
SEEN = event_proposal(
    "p4",
    "Seen in clinic two weeks ago",
    "Seen in clinic",
    time=time_proposal("p4", "two weeks ago"),
)
RADIOGRAPH = procedure_proposal(
    "p2",
    "Chest radiograph on admission",
    "Chest radiograph",
    time=time_proposal("p2", "on admission"),
)
APPENDECTOMY = procedure_proposal(
    "p2",
    "Appendectomy in 1989",
    "Appendectomy",
    modality="historical",
    time=time_proposal("p2", "in 1989"),
)
REPEAT = procedure_proposal(
    "p3",
    "Repeat chest radiograph planned in six weeks",
    "Repeat chest radiograph",
    modality="planned",
    time=time_proposal("p3", "in six weeks"),
)
BIOPSY = procedure_proposal("p3", "Biopsy declined", "Biopsy", polarity="negated")
EVERYTHING = reply(
    proposal("p2", "consolidation"),
    procedures=(RADIOGRAPH, APPENDECTOMY, REPEAT, BIOPSY),
    events=(ADMITTED, DISCHARGED, SEEN),
)


def _by_text(facts: list[Fact]) -> dict[str, Fact]:
    named: dict[str, Fact] = {}
    for fact in facts:
        content = fact.content
        if isinstance(content, ProcedureContent):
            named[content.procedure_text] = fact
        elif isinstance(content, EventContent):
            named[content.event_text] = fact
    return named


def _rejections(db: Database) -> list[tuple[int, str, str]]:
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT proposal_index, layer, reason_code FROM ai_invocation_rejection "
            "ORDER BY proposal_index"
        ).fetchall()
    return [(r["proposal_index"], r["layer"], r["reason_code"]) for r in rows]


def test_a_run_stores_procedures_and_events_with_their_time_and_provenance(
    db: Database, store: BlobStore
) -> None:
    document = parsed_document(db, store, NOTE, document_date=("2024-03-18", "day"))
    queue_extraction(db, document)
    run_extract(db, always(EVERYTHING))

    (run,) = extract_runs(db, document)
    assert (run.status, run.error_code) == ("succeeded", None)
    assert (run.component_name, run.component_version) == ("extract_facts", "2")
    assert (run.proposals_accepted, run.proposals_corroborated, run.proposals_rejected) == (8, 0, 0)

    facts = facts_of(db, document)
    assert sorted(f.fact_type for f in facts) == ["condition"] + ["event"] * 3 + ["procedure"] * 4
    for fact in facts:
        assert (fact.origin, fact.verification_state) == ("ai_extracted", "unverified")
        assert fact.producer.component_name == "extract_facts"
        assert fact.producer.component_version == "2"
        assert [e.role for e in fact.evidence if e.role == "supports"]


def test_a_stated_date_is_placed_and_keeps_its_words_and_its_own_evidence(
    db: Database, store: BlobStore
) -> None:
    document = parsed_document(db, store, NOTE, document_date=("2024-03-18", "day"))
    queue_extraction(db, document)
    run_extract(db, always(EVERYTHING))

    named = _by_text(facts_of(db, document))
    admitted = named["Admitted"]
    assert admitted.temporal is not None
    assert (admitted.temporal.basis, admitted.temporal.phrase) == ("stated_date", "2024-03-04")
    assert (admitted.temporal.start, admitted.temporal.end) == (date(2024, 3, 4), date(2024, 3, 4))
    assert admitted.temporal.precision == "day"
    context = [e for e in admitted.evidence if e.role == "context"]
    assert [e.quote for e in context] == ["2024-03-04"]
    assert context[0].id == admitted.temporal.phrase_evidence_id

    appendectomy = named["Appendectomy"]
    assert appendectomy.temporal is not None
    assert appendectomy.temporal.precision == "year"
    assert (appendectomy.temporal.start, appendectomy.temporal.end) == (
        date(1989, 1, 1),
        date(1989, 12, 31),
    )
    assert appendectomy.modality == "historical"


def test_a_relative_time_names_the_document_date_it_was_worked_out_from(
    db: Database, store: BlobStore
) -> None:
    document = parsed_document(db, store, NOTE, document_date=("2024-03-18", "day"))
    queue_extraction(db, document)
    run_extract(db, always(EVERYTHING))

    seen = _by_text(facts_of(db, document))["Seen in clinic"]
    assert seen.temporal is not None
    assert seen.temporal.basis == "relative_to_document_date"
    assert (seen.temporal.anchor_start, seen.temporal.anchor_precision) == (
        date(2024, 3, 18),
        "day",
    )


def test_without_a_document_date_a_relative_time_stays_unresolved(
    db: Database, store: BlobStore
) -> None:
    document = parsed_document(db, store, NOTE)
    queue_extraction(db, document)
    run_extract(db, always(EVERYTHING))

    seen = _by_text(facts_of(db, document))["Seen in clinic"]
    assert seen.temporal is not None
    assert (seen.temporal.basis, seen.temporal.phrase) == ("unresolved", "two weeks ago")
    assert (seen.temporal.start, seen.temporal.end) == (None, None)


def test_words_that_cannot_be_placed_are_kept_unresolved_and_a_missing_time_is_not_stated(
    db: Database, store: BlobStore
) -> None:
    document = parsed_document(db, store, NOTE, document_date=("2024-03-18", "day"))
    queue_extraction(db, document)
    run_extract(db, always(EVERYTHING))

    named = _by_text(facts_of(db, document))
    repeat = named["Repeat chest radiograph"]  # "in six weeks" looks forward: not in the grammar
    assert repeat.temporal is not None
    assert (repeat.temporal.basis, repeat.temporal.phrase) == ("unresolved", "in six weeks")
    assert repeat.modality == "planned"
    radiograph = named["Chest radiograph"]  # "on admission" refers to another event
    assert radiograph.temporal is not None
    assert radiograph.temporal.basis == "unresolved"
    biopsy = named["Biopsy"]  # the note gives it no time: nothing is filled in
    assert biopsy.temporal is not None
    assert (biopsy.temporal.basis, biopsy.temporal.phrase) == ("not_stated", None)
    assert biopsy.polarity == "negated"


def test_a_proposal_the_note_does_not_support_is_rejected_and_nothing_partial_is_stored(
    db: Database, store: BlobStore
) -> None:
    document = parsed_document(db, store, NOTE)
    queue_extraction(db, document)
    invented = procedure_proposal("p2", "Appendectomy in 1990", "Appendectomy")
    wrong_words = event_proposal("p1", "Admitted: 2024-03-04", "Transferred")
    run_extract(db, always(reply(procedures=(invented, APPENDECTOMY), events=(wrong_words,))))

    (run,) = extract_runs(db, document)
    assert (run.proposals_accepted, run.proposals_rejected) == (1, 2)
    assert _rejections(db) == [
        (0, "evidence", "quote_not_found"),
        (2, "domain", "event_not_in_quote"),
    ]
    assert [f.fact_type for f in facts_of(db, document)] == ["procedure"]


def test_extracting_again_corroborates_and_never_undoes_a_human_decision(
    db: Database, store: BlobStore
) -> None:
    document = parsed_document(db, store, NOTE, document_date=("2024-03-18", "day"))
    queue_extraction(db, document)
    run_extract(db, always(EVERYTHING))
    first = _by_text(facts_of(db, document))

    verified = first["Appendectomy"]
    verification_service.decide(db, get_actor(), verified.id, DecisionRequest(decision="verify"))
    rejected = first["Biopsy"]
    verification_service.decide(
        db, get_actor(), rejected.id, DecisionRequest(decision="reject", reason="not a procedure")
    )

    # A second extraction of the same version is a new run only if something about it differs;
    # asking with another model name makes one, and it must find the same facts.
    queue_extraction(db, document, model="scripted-model-2")
    run_extract(db, always(EVERYTHING), model="scripted-model-2")

    runs = extract_runs(db, document)
    assert [r.status for r in runs] == ["succeeded", "succeeded"]
    assert (runs[1].proposals_accepted, runs[1].proposals_corroborated) == (8, 8)

    again = _by_text(facts_of(db, document))
    assert {t: f.id for t, f in again.items()} == {
        t: f.id for t, f in first.items() if t != "Biopsy"
    }  # the rejected one is left out of the default list, and was not made again
    assert again["Appendectomy"].verification_state == "verified"
    assert len(again["Appendectomy"].evidence) > len(first["Appendectomy"].evidence)
    total = fact_service.list_facts_for_version(
        db, document.id, document.latest_version.id, limit=100, cursor=None, include_rejected=True
    )
    assert len(total.items) == 8  # eight facts, however many times it was asked
