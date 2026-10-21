"""Deciding a mapping through the service: the machinery of ADR-0018 on a second target (ADR-0020).

A reviewer verifies, rejects, or reopens a mapping; a stale or repeated request is answered rather
than applied twice; and nothing a reviewer says is anywhere but in the decision record.
"""

from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.type.document import Document
from medatlas.platform.actor import LOCAL_USER_ID, Actor, get_actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.terminology.service import mapping_service
from medatlas.verification.service import mapping_decision_service as service
from medatlas.verification.service import transitions
from medatlas.verification.type.mapping_decision import (
    MappingDecisionKind,
    MappingDecisionOutcome,
    MappingDecisionRequest,
)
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
from tests.db.verification_helpers import new_reviewer

ACTOR = get_actor()


@pytest.fixture
def mapping(db: Database, store: BlobStore) -> UUID:
    """One unverified mapping (the medicine `metformin`, matched by its display text)."""
    load_terminology(db)
    document = document_with_facts(db, store)
    queue_normalization(db, document)
    run_normalize(db, answers({"SOB": (SAMPLE, "COND-DYSPNOEA")}))
    return by_text(mappings_of(db, document))["metformin"].id


def _decide(
    db: Database,
    mapping_id: UUID,
    decision: MappingDecisionKind,
    *,
    expected: int | None = None,
    reason: str | None = None,
    actor: Actor = ACTOR,
) -> MappingDecisionOutcome:
    return service.decide(
        db,
        actor,
        mapping_id,
        MappingDecisionRequest(decision=decision, expected_decision_number=expected, reason=reason),
    )


def _error(db: Database, mapping_id: UUID, decision: MappingDecisionKind, **kw: object) -> AppError:
    with pytest.raises(AppError) as error:
        _decide(db, mapping_id, decision, **kw)  # type: ignore[arg-type]
    return error.value


# --- the moves ----------------------------------------------------------------------------------


def test_the_move_table_is_the_one_in_the_database() -> None:
    legal = {
        ("verify", "unverified"): "verified",
        ("reject", "unverified"): "rejected",
        ("reopen", "verified"): "unverified",
        ("reopen", "rejected"): "unverified",
    }
    assert legal == transitions.MAPPING_TRANSITIONS
    assert {decision for decision, _ in transitions.MAPPING_TRANSITIONS} == {
        "verify",
        "reject",
        "reopen",
    }  # and so no correction


def test_a_mapping_is_verified_and_the_decision_is_recorded(db: Database, mapping: UUID) -> None:
    outcome = _decide(db, mapping, "verify")
    assert outcome.created is True
    assert (outcome.mapping.verification_state, outcome.mapping.decision_number) == ("verified", 1)
    assert (outcome.decision.decision, outcome.decision.from_state, outcome.decision.to_state) == (
        "verify",
        "unverified",
        "verified",
    )
    assert outcome.decision.reviewer_id == LOCAL_USER_ID
    assert outcome.decision.reviewer_label


def test_a_rejection_needs_a_reason_and_keeps_it(db: Database, mapping: UUID) -> None:
    assert _error(db, mapping, "reject").code == "decision_reason_required"
    assert _error(db, mapping, "reject", reason="   ").code == "decision_reason_required"
    outcome = _decide(db, mapping, "reject", reason="  it is the wrong medicine  ")
    assert outcome.mapping.verification_state == "rejected"
    assert outcome.decision.reason == "it is the wrong medicine"


def test_a_mapping_is_reopened_and_decided_again_and_every_decision_stays(
    db: Database, mapping: UUID
) -> None:
    _decide(db, mapping, "verify")
    _decide(db, mapping, "reopen", expected=1)
    reopened = mapping_service.get_mapping(db, mapping)
    assert (reopened.verification_state, reopened.decision_number) == ("unverified", 2)
    _decide(db, mapping, "reject", expected=2, reason="changed my mind")
    history = service.history(db, mapping)
    assert [(d.decision_number, d.decision, d.to_state) for d in history] == [
        (1, "verify", "verified"),
        (2, "reopen", "unverified"),
        (3, "reject", "rejected"),
    ]


@pytest.mark.parametrize(
    ("first", "second"),
    [("verify", "verify"), ("verify", "reject"), ("reject", "verify"), ("reject", "reject")],
)
def test_a_decided_mapping_must_be_reopened_before_it_is_decided_again(
    db: Database, mapping: UUID, first: MappingDecisionKind, second: MappingDecisionKind
) -> None:
    _decide(db, mapping, first, reason="because")
    error = _error(db, mapping, second, expected=1, reason="because")
    assert (error.code, error.status_code) == ("invalid_transition", 409)


def test_an_unverified_mapping_cannot_be_reopened(db: Database, mapping: UUID) -> None:
    error = _error(db, mapping, "reopen")
    assert (error.code, error.status_code) == ("invalid_transition", 409)


def test_a_mapping_has_no_correction() -> None:
    """The request type has no such decision, so it never reaches the service."""
    with pytest.raises(ValidationError):
        MappingDecisionRequest.model_validate({"decision": "correct", "reason": "x"})
    with pytest.raises(ValidationError):
        MappingDecisionRequest.model_validate({"decision": "verify", "correction": {}})


# --- concurrency and repeats --------------------------------------------------------------------


def test_a_decision_made_since_the_mapping_was_opened_is_refused(
    db: Database, mapping: UUID
) -> None:
    _decide(db, mapping, "verify")
    error = _error(db, mapping, "reject", expected=None, reason="too late")
    assert (error.code, error.status_code) == ("decision_conflict", 409)
    assert mapping_service.get_mapping(db, mapping).verification_state == "verified"


def test_the_same_request_sent_again_is_answered_not_applied_twice(
    db: Database, mapping: UUID
) -> None:
    first = _decide(db, mapping, "verify", expected=None)
    again = _decide(db, mapping, "verify", expected=None)
    assert (first.created, again.created) == (True, False)
    assert again.decision.id == first.decision.id
    assert len(service.history(db, mapping)) == 1


def test_a_repeat_with_another_reason_or_another_reviewer_is_a_conflict(
    db: Database, mapping: UUID
) -> None:
    _decide(db, mapping, "reject", reason="the first reason")
    assert _error(db, mapping, "reject", reason="another reason").code == "decision_conflict"
    other = Actor(user_id=new_reviewer_id(db))
    assert _error(db, mapping, "reject", reason="the first reason", actor=other).code == (
        "decision_conflict"
    )


def new_reviewer_id(db: Database) -> UUID:
    with db.transaction() as conn:
        return new_reviewer(conn)


def test_a_wrong_expected_number_is_a_conflict_even_on_an_undecided_mapping(
    db: Database, mapping: UUID
) -> None:
    error = _error(db, mapping, "verify", expected=5)
    assert (error.code, error.status_code) == ("decision_conflict", 409)


def test_two_reviewers_take_turns_and_the_second_is_told(db: Database, mapping: UUID) -> None:
    other = Actor(user_id=new_reviewer_id(db))
    _decide(db, mapping, "verify", actor=ACTOR)
    error = _error(db, mapping, "reject", expected=None, reason="mine", actor=other)
    assert error.code == "decision_conflict"
    _decide(db, mapping, "reopen", expected=1, actor=other)
    history = service.history(db, mapping)
    assert [d.reviewer_id == other.user_id for d in history] == [False, True]


# --- reasons and what is kept -------------------------------------------------------------------


@pytest.mark.parametrize("reason", ["bad \x00 reason", "bell \x07"])
def test_a_reason_that_cannot_be_stored_is_refused(
    db: Database, mapping: UUID, reason: str
) -> None:
    error = _error(db, mapping, "reject", reason=reason)
    assert (error.code, error.status_code) == ("invalid_reason", 422)
    assert mapping_service.get_mapping(db, mapping).verification_state == "unverified"


def test_a_reason_longer_than_the_limit_is_not_a_request(db: Database) -> None:
    with pytest.raises(ValidationError, match="at most 1000"):
        MappingDecisionRequest(decision="reject", reason="x" * 1001)


def test_a_reason_may_run_over_several_lines(db: Database, mapping: UUID) -> None:
    outcome = _decide(db, mapping, "reject", reason="first line\nsecond line")
    assert outcome.decision.reason == "first line\nsecond line"


def test_a_mapping_that_does_not_exist_is_not_found(db: Database) -> None:
    assert _error(db, uuid4(), "verify").status_code == 404
    with pytest.raises(AppError) as error:
        service.history(db, uuid4())
    assert (error.value.code, error.value.status_code) == ("mapping_not_found", 404)


def test_deciding_a_mapping_leaves_the_fact_it_is_about_alone(
    db: Database, store: BlobStore
) -> None:
    from medatlas.fact.service import fact_service

    load_terminology(db)
    document = document_with_facts(db, store)
    queue_normalization(db, document)
    run_normalize(db, answers({}))
    metformin = by_text(mappings_of(db, document))["metformin"]
    before = fact_service.get_fact(db, metformin.fact_id)
    _decide(db, metformin.id, "reject", reason="no")
    after = fact_service.get_fact(db, metformin.fact_id)
    assert after == before
    assert (after.verification_state, after.decision_number) == ("unverified", None)
    assert isinstance(document, Document)
