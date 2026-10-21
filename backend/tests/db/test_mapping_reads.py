"""Reading mappings: a version's, a fact's, and the review queue (ADR-0020)."""

from uuid import UUID, uuid4

import pytest

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.type.document import Document
from medatlas.fact.type.fact import ConditionRevisionContent
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.terminology.service import mapping_service
from medatlas.verification.service import mapping_decision_service, verification_service
from medatlas.verification.type.mapping_decision import MappingDecisionRequest
from medatlas.verification.type.verification import DecisionRequest
from tests.db.extraction_helpers import facts_of
from tests.db.normalize_helpers import (
    SAMPLE,
    by_text,
    document_with_facts,
    load_terminology,
    mappings_of,
    queue_normalization,
    run_normalize,
)
from tests.db.normalize_helpers import answering as answers

SOB = (SAMPLE, "COND-DYSPNOEA")


@pytest.fixture
def document(db: Database, store: BlobStore) -> Document:
    load_terminology(db)
    document = document_with_facts(db, store)
    queue_normalization(db, document)
    run_normalize(db, answers({"SOB": SOB}))
    return document


def _reject(db: Database, mapping_id: UUID) -> None:
    mapping_decision_service.decide(
        db, get_actor(), mapping_id, MappingDecisionRequest(decision="reject", reason="no")
    )


# --- a version's mappings -----------------------------------------------------------------------


def test_a_versions_mappings_come_in_the_order_the_facts_were_extracted(
    db: Database, document: Document
) -> None:
    mappings = mappings_of(db, document)
    assert [(m.fact_type, m.field, m.source_text) for m in mappings] == [
        ("condition", "condition_text", "high blood pressure"),
        ("condition", "condition_text", "SOB"),
        ("observation", "observation_name", "Haemoglobin"),
        ("observation", "observation_unit", "g/L"),
        ("medication_statement", "medication_substance", "metformin"),
    ]


def test_a_mapping_carries_the_concept_the_system_and_how_it_was_found(
    db: Database, document: Document
) -> None:
    sob = by_text(mappings_of(db, document))["SOB"]
    assert (sob.concept.code, sob.concept.display, sob.concept.domain) == (
        "COND-DYSPNOEA",
        "Shortness of breath",
        "condition",
    )
    assert (sob.concept.system.code, sob.concept.system.version) == ("medatlas-sample", "1")
    assert (sob.method, sob.run.component_name, sob.run.provider) == (
        "ai_suggested",
        "normalize_terms",
        "fake",
    )
    assert sob.run.finished_at is not None


def test_a_rejected_mapping_is_left_out_unless_asked_for(db: Database, document: Document) -> None:
    sob = by_text(mappings_of(db, document))["SOB"]
    _reject(db, sob.id)
    assert "SOB" not in by_text(mappings_of(db, document))
    shown = by_text(mappings_of(db, document, include_rejected=True))
    assert shown["SOB"].verification_state == "rejected"


def test_the_mappings_of_a_rejected_fact_are_left_out_unless_asked_for(
    db: Database, document: Document
) -> None:
    metformin = next(f for f in facts_of(db, document) if f.fact_type == "medication_statement")
    verification_service.decide(
        db, get_actor(), metformin.id, DecisionRequest(decision="reject", reason="not stated")
    )
    assert "metformin" not in by_text(mappings_of(db, document))
    assert "metformin" in by_text(mappings_of(db, document, include_rejected=True))


def test_a_version_is_paged_without_skipping_or_repeating(db: Database, document: Document) -> None:
    seen: list[UUID] = []
    cursor: str | None = None
    while True:
        page = mapping_service.list_version_mappings(
            db, document.id, document.latest_version.id, limit=2, cursor=cursor
        )
        seen.extend(m.id for m in page.items)
        cursor = page.next_cursor
        if cursor is None:
            break
    assert seen == [m.id for m in mappings_of(db, document)]
    assert len(set(seen)) == 5


def test_a_mapping_decided_between_pages_does_not_disturb_the_paging(
    db: Database, document: Document
) -> None:
    first = mapping_service.list_version_mappings(
        db, document.id, document.latest_version.id, limit=2, cursor=None
    )
    _reject(db, first.items[0].id)  # leaves the default view while the reader is mid-way
    second = mapping_service.list_version_mappings(
        db, document.id, document.latest_version.id, limit=2, cursor=first.next_cursor
    )
    assert len(first.items) == 2
    assert len(second.items) == 2
    assert {m.id for m in first.items}.isdisjoint({m.id for m in second.items})


def test_an_unknown_version_or_a_bad_cursor_is_an_error(db: Database, document: Document) -> None:
    with pytest.raises(AppError) as unknown:
        mapping_service.list_version_mappings(db, document.id, uuid4(), limit=5, cursor=None)
    assert (unknown.value.code, unknown.value.status_code) == ("document_version_not_found", 404)
    with pytest.raises(AppError) as bad:
        mapping_service.list_version_mappings(
            db, document.id, document.latest_version.id, limit=5, cursor="nonsense"
        )
    assert (bad.value.code, bad.value.status_code) == ("invalid_cursor", 422)


# --- a fact's mappings, across revisions --------------------------------------------------------


def test_a_corrected_fact_keeps_the_mapping_of_its_earlier_wording(
    db: Database, document: Document
) -> None:
    sob_fact = next(
        f for f in facts_of(db, document) if getattr(f.content, "condition_text", "") == "SOB"
    )
    verification_service.decide(
        db,
        get_actor(),
        sob_fact.id,
        DecisionRequest(
            decision="correct",
            reason="spelled out",
            correction=ConditionRevisionContent(
                fact_type="condition",
                condition_text="dyspnoea",
                polarity="affirmed",
                experiencer="subject",
                modality="actual",
                certainty="stated",
            ),
        ),
    )
    queue_normalization(db, document, model="another-model-2")
    run_normalize(db, answers({}), model="another-model-2")

    mappings = mapping_service.list_fact_mappings(db, sob_fact.id)
    assert [(m.revision_number, m.source_text, m.method) for m in mappings] == [
        (2, "dyspnoea", "rule"),  # the reviewer's wording, newest first
        (1, "SOB", "ai_suggested"),  # the model's wording, still mapped as it was
    ]
    assert {m.concept.code for m in mappings} == {"COND-DYSPNOEA"}


def test_a_fact_that_does_not_exist_has_no_mappings(db: Database, document: Document) -> None:
    with pytest.raises(AppError) as error:
        mapping_service.list_fact_mappings(db, uuid4())
    assert (error.value.code, error.value.status_code) == ("fact_not_found", 404)


# --- the review queue ---------------------------------------------------------------------------


def test_the_queue_puts_what_a_model_suggested_first_then_synonyms_then_exact_matches(
    db: Database, document: Document
) -> None:
    page = mapping_service.list_for_review(
        db, state="unverified", field=None, limit=50, cursor=None
    )
    assert [e.mapping.method for e in page.items] == [
        "ai_suggested",
        "rule",
        "exact",
        "exact",
        "exact",
    ]
    assert [e.mapping.source_text for e in page.items][:2] == ["SOB", "high blood pressure"]


def test_the_queue_can_be_limited_to_one_wording_and_shows_the_document(
    db: Database, document: Document
) -> None:
    page = mapping_service.list_for_review(
        db, state="unverified", field="observation_unit", limit=50, cursor=None
    )
    (entry,) = page.items
    assert entry.mapping.source_text == "g/L"
    assert entry.context.document_id == document.id
    assert entry.context.version_id == document.latest_version.id
    assert entry.context.file_name
    assert entry.context.subject_label == "SYN-0001"


def test_a_prompt_is_named_only_for_a_mapping_a_model_suggested(
    db: Database, document: Document
) -> None:
    page = mapping_service.list_for_review(
        db, state="unverified", field=None, limit=50, cursor=None
    )
    prompts = {
        e.mapping.method: (e.context.prompt_name, e.context.prompt_version) for e in page.items
    }
    assert prompts["ai_suggested"] == ("suggest_concepts", 1)
    assert prompts["rule"] == (None, None)
    assert prompts["exact"] == (None, None)


def test_the_queue_is_paged_in_a_stable_order(db: Database, document: Document) -> None:
    seen: list[UUID] = []
    cursor: str | None = None
    while True:
        page = mapping_service.list_for_review(
            db, state="unverified", field=None, limit=2, cursor=cursor
        )
        seen.extend(e.mapping.id for e in page.items)
        cursor = page.next_cursor
        if cursor is None:
            break
    assert len(seen) == len(set(seen)) == 5
    whole = mapping_service.list_for_review(
        db, state="unverified", field=None, limit=50, cursor=None
    )
    assert seen == [e.mapping.id for e in whole.items]


def test_a_mapping_decided_while_paging_does_not_make_the_queue_skip_another(
    db: Database, document: Document
) -> None:
    first = mapping_service.list_for_review(
        db, state="unverified", field=None, limit=2, cursor=None
    )
    mapping_decision_service.decide(
        db,
        get_actor(),
        first.items[0].mapping.id,
        MappingDecisionRequest(decision="verify"),
    )
    second = mapping_service.list_for_review(
        db, state="unverified", field=None, limit=2, cursor=first.next_cursor
    )
    assert next(e.mapping.id for e in second.items) != first.items[0].mapping.id
    third = mapping_service.list_for_review(
        db, state="unverified", field=None, limit=50, cursor=second.next_cursor
    )
    assert len(second.items) + len(third.items) == 3  # the three after the first page, none lost


def test_each_state_is_listed_so_a_decision_can_be_found_and_reopened(
    db: Database, document: Document
) -> None:
    mappings = by_text(mappings_of(db, document))
    _reject(db, mappings["SOB"].id)
    mapping_decision_service.decide(
        db, get_actor(), mappings["metformin"].id, MappingDecisionRequest(decision="verify")
    )
    states = {
        state: [
            e.mapping.source_text
            for e in mapping_service.list_for_review(
                db,
                state=state,
                field=None,
                limit=50,
                cursor=None,
            ).items
        ]
        for state in ("unverified", "verified", "rejected")
    }
    assert states["verified"] == ["metformin"]
    assert states["rejected"] == ["SOB"]
    assert len(states["unverified"]) == 3


def test_one_mapping_can_be_read_in_any_state_with_its_document(
    db: Database, document: Document
) -> None:
    sob = by_text(mappings_of(db, document))["SOB"]
    _reject(db, sob.id)
    entry = mapping_service.get_for_review(db, sob.id)
    assert (entry.mapping.verification_state, entry.mapping.decision_number) == ("rejected", 1)
    assert entry.context.document_id == document.id
    with pytest.raises(AppError) as error:
        mapping_service.get_for_review(db, uuid4())
    assert (error.value.code, error.value.status_code) == ("mapping_not_found", 404)


def test_a_bad_review_cursor_is_a_client_error(db: Database, document: Document) -> None:
    with pytest.raises(AppError) as error:
        mapping_service.list_for_review(db, state="unverified", field=None, limit=5, cursor="x")
    assert (error.value.code, error.value.status_code) == ("invalid_cursor", 422)
