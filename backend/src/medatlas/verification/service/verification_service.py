"""Deciding a fact: verify, correct, reject, or reopen it (ADR-0018, DATA-MODEL 3.13).

A decision is a human action, recorded with who made it, when, and why, and a fact's state is only
ever the result of its latest decision. Nothing here (or anywhere) decides for a reviewer: there is
no automatic verification, and nothing is verified because a model was confident.

The whole decision happens in one transaction: the fact's row is locked, the request is checked
against where the fact stands, a correction is written as a new revision, the decision is recorded,
and the fact is moved onto it. Locking makes two reviewers take turns; the database then refuses any
combination the code got wrong (migration 0015).
"""

import re
from uuid import UUID

from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import DecisionContext, RevisionContent
from medatlas.platform.actor import Actor
from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from medatlas.verification.repo import verification_repo
from medatlas.verification.service import transitions
from medatlas.verification.type.verification import (
    MAX_REASON_LENGTH,
    Decision,
    DecisionOutcome,
    DecisionRequest,
    FactHistory,
)

# A reason may run over several lines but holds no other control character (a NUL cannot be
# stored).
_BAD_REASON_CHARACTER = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def _clean_reason(reason: str | None) -> str | None:
    """The reason trimmed, or None if it says nothing."""
    if reason is None:
        return None
    text = reason.strip()
    if not text:
        return None
    if len(text) > MAX_REASON_LENGTH or _BAD_REASON_CHARACTER.search(text):
        raise AppError("invalid_reason", "The reason is not valid", status_code=422)
    return text


def _check_request(request: DecisionRequest, reason: str | None) -> None:
    """What must be true of the request whatever the fact looks like (errors are 422)."""
    if request.decision in ("correct", "reject") and reason is None:
        raise AppError(
            "decision_reason_required", "A reason is required for this decision", status_code=422
        )
    if request.decision == "correct" and request.correction is None:
        raise AppError("correction_required", "A correction needs its content", status_code=422)
    if request.decision != "correct" and request.correction is not None:
        raise AppError(
            "correction_not_allowed", "Only a correction carries content", status_code=422
        )


def _is_repeat(
    conn: Connection,
    latest: Decision | None,
    context: DecisionContext,
    actor: Actor,
    request: DecisionRequest,
    reason: str | None,
) -> bool:
    """Is this the request that made the fact's latest decision, sent again?

    A client that did not see the answer sends the same request with the same expectation. The
    fact has since moved by exactly that decision, so it is answered with that decision and not
    refused or applied twice.
    """
    expected = request.expected_decision_number or 0
    if latest is None or latest.decision_number != expected + 1:
        return False
    if (
        latest.decision != request.decision
        or latest.reviewer_id != actor.user_id
        or latest.reason != reason
    ):
        return False
    if request.decision == "correct":
        return fact_service.current_content(conn, context.fact_id) == request.correction
    return True


def decide(db: Database, actor: Actor, fact_id: UUID, request: DecisionRequest) -> DecisionOutcome:
    """Record one decision about a fact, or answer a repeat of one already made."""
    reason = _clean_reason(request.reason)
    _check_request(request, reason)
    with db.transaction() as conn:
        context = fact_service.lock_for_decision(conn, fact_id)
        latest = verification_repo.latest(conn, fact_id)
        if (request.expected_decision_number or 0) != (context.last_decision_number or 0):
            if latest is not None and _is_repeat(conn, latest, context, actor, request, reason):
                return DecisionOutcome(
                    decision=latest, fact=fact_service.load_fact(conn, fact_id), created=False
                )
            raise AppError(
                "decision_conflict",
                "The fact was decided since it was opened",
                status_code=409,
            )
        to_state = transitions.next_state(request.decision, context.state)
        if to_state is None:
            raise AppError(
                "invalid_transition",
                "That decision is not possible from the fact's current state",
                status_code=409,
            )
        revision_number = context.revision_number
        if request.decision == "correct":
            correction: RevisionContent | None = request.correction
            assert correction is not None  # noqa: S101  (checked above)
            revision_number = fact_service.write_correction(
                conn, context, actor.user_id, correction
            )
        decision = verification_repo.insert(
            conn,
            fact_id=fact_id,
            decision_number=(context.last_decision_number or 0) + 1,
            decision=request.decision,
            from_state=context.state,
            to_state=to_state,
            revision_number=revision_number,
            reviewer_id=actor.user_id,
            reason=reason,
        )
        fact_service.apply_decision(
            conn, fact_id, state=to_state, decision_number=decision.decision_number
        )
        return DecisionOutcome(
            decision=decision, fact=fact_service.load_fact(conn, fact_id), created=True
        )


def history(db: Database, fact_id: UUID) -> FactHistory:
    """Every decision and every revision of a fact, oldest first (404 if there is no such fact)."""
    revisions = fact_service.list_revisions(db, fact_id)
    with db.transaction() as conn:
        return FactHistory(
            decisions=verification_repo.list_for_fact(conn, fact_id), revisions=revisions
        )
