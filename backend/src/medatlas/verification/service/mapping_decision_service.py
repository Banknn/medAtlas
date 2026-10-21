"""Deciding a mapping: verify it, reject it, or reopen it (ADR-0020, on the machinery of ADR-0018).

The rules are those of deciding a fact, minus the correction. A decision is a human action,
recorded with who made it, when, and why; a mapping's state is only ever the result of its latest
decision; nothing is verified because a matcher or a model was sure. The whole decision happens in
one transaction: the mapping's row is locked, the request is checked against where the mapping
stands, the decision is recorded, and the mapping is moved onto it. The database then refuses any
combination the code got wrong (migration 0016).
"""

from uuid import UUID

from medatlas.platform.actor import Actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.terminology.service import mapping_service
from medatlas.verification.repo import mapping_decision_repo
from medatlas.verification.service import transitions
from medatlas.verification.service.verification_service import clean_reason
from medatlas.verification.type.mapping_decision import (
    MappingDecision,
    MappingDecisionOutcome,
    MappingDecisionRequest,
)


def _is_repeat(
    latest: MappingDecision | None,
    actor: Actor,
    request: MappingDecisionRequest,
    reason: str | None,
) -> bool:
    """Is this the request that made the mapping's latest decision, sent again?

    A client that did not see the answer sends the same request with the same expectation. The
    mapping has since moved by exactly that decision, so it is answered with that decision and not
    refused or applied twice.
    """
    expected = request.expected_decision_number or 0
    return (
        latest is not None
        and latest.decision_number == expected + 1
        and latest.decision == request.decision
        and latest.reviewer_id == actor.user_id
        and latest.reason == reason
    )


def decide(
    db: Database, actor: Actor, mapping_id: UUID, request: MappingDecisionRequest
) -> MappingDecisionOutcome:
    """Record one decision about a mapping, or answer a repeat of one already made."""
    reason = clean_reason(request.reason)
    if request.decision == "reject" and reason is None:
        raise AppError(
            "decision_reason_required", "A reason is required for this decision", status_code=422
        )
    with db.transaction() as conn:
        context = mapping_service.lock_for_decision(conn, mapping_id)
        latest = mapping_decision_repo.latest(conn, mapping_id)
        if (request.expected_decision_number or 0) != (context.last_decision_number or 0):
            if _is_repeat(latest, actor, request, reason):
                assert latest is not None  # noqa: S101  (a repeat is a latest decision)
                return MappingDecisionOutcome(
                    decision=latest,
                    mapping=mapping_service.load_mapping(conn, mapping_id),
                    created=False,
                )
            raise AppError(
                "decision_conflict",
                "The mapping was decided since it was opened",
                status_code=409,
            )
        to_state = transitions.next_mapping_state(request.decision, context.state)
        if to_state is None:
            raise AppError(
                "invalid_transition",
                "That decision is not possible from the mapping's current state",
                status_code=409,
            )
        decision = mapping_decision_repo.insert(
            conn,
            mapping_id=mapping_id,
            decision_number=(context.last_decision_number or 0) + 1,
            decision=request.decision,
            from_state=context.state,
            to_state=to_state,
            reviewer_id=actor.user_id,
            reason=reason,
        )
        mapping_service.apply_decision(
            conn, mapping_id, state=to_state, decision_number=decision.decision_number
        )
        return MappingDecisionOutcome(
            decision=decision,
            mapping=mapping_service.load_mapping(conn, mapping_id),
            created=True,
        )


def history(db: Database, mapping_id: UUID) -> list[MappingDecision]:
    """Every decision about a mapping, oldest first (404 if there is no such mapping)."""
    mapping_service.get_mapping(db, mapping_id)  # 404 for an unknown mapping
    with db.transaction() as conn:
        return mapping_decision_repo.list_for_mapping(conn, mapping_id)
