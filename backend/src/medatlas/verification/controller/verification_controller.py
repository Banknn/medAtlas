"""HTTP boundary for human verification: deciding a fact, its history, and the review list.

Controllers stay thin: they parse the request, take the actor from the request context, call one
service method, and map the result. The decision rules live in `verification_service` and the
database. Responses carry document content and the reviewer's own words, so they are never cached.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from medatlas.fact.controller.fact_controller import fact_response
from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import (
    FactType,
    ReviewEntry,
    RevisionResponse,
    RevisionView,
    VerificationState,
)
from medatlas.platform.actor import Actor, get_actor
from medatlas.platform.db import Database
from medatlas.platform.deps import get_database
from medatlas.platform.errors import problem_responses
from medatlas.platform.purpose import PURPOSE_FILTER_HELP, SubjectPurposeFilter
from medatlas.verification.service import verification_service
from medatlas.verification.type.verification import (
    Decision,
    DecisionRequest,
    DecisionResponse,
    DecisionResultResponse,
    FactHistory,
    FactHistoryResponse,
    ReviewDocumentResponse,
    ReviewItemResponse,
    ReviewPageResponse,
    ReviewPromptResponse,
)

DEFAULT_REVIEW_PAGE_SIZE = 25
MAX_REVIEW_PAGE_SIZE = 100

router = APIRouter(tags=["verification"], responses=problem_responses(422))


def _decision_response(decision: Decision) -> DecisionResponse:
    return DecisionResponse(
        id=decision.id,
        fact_id=decision.fact_id,
        decision_number=decision.decision_number,
        decision=decision.decision,
        from_state=decision.from_state,
        to_state=decision.to_state,
        revision_number=decision.revision_number,
        reviewer_id=decision.reviewer_id,
        reviewer_label=decision.reviewer_label,
        reason=decision.reason,
        decided_at=decision.decided_at,
    )


def _revision_response(revision: RevisionView) -> RevisionResponse:
    return RevisionResponse(
        revision_number=revision.revision_number,
        created_at=revision.created_at,
        written_by="extraction" if revision.created_by_run_id is not None else "reviewer",
        run_id=revision.created_by_run_id,
        reviewer_id=revision.created_by_user_id,
        content=revision.content,
    )


def history_response(history: FactHistory) -> FactHistoryResponse:
    """A fact's decisions and revisions as the API returns them (provenance reuses it)."""
    return FactHistoryResponse(
        decisions=[_decision_response(d) for d in history.decisions],
        revisions=[_revision_response(r) for r in history.revisions],
    )


def _review_item(entry: ReviewEntry) -> ReviewItemResponse:
    context = entry.context
    return ReviewItemResponse(
        fact=fact_response(entry.fact),
        decision_number=entry.fact.decision_number,
        document=ReviewDocumentResponse.model_validate(
            {
                "document_id": context.document_id,
                "version_id": context.version_id,
                "file_name": context.file_name,
                "document_type": context.document_type,  # a name stored by the database
                "subject_label": context.subject_label,
            }
        ),
        prompt=ReviewPromptResponse(name=context.prompt_name, version=context.prompt_version),
        reasons=list(entry.reasons),
    )


@router.post(
    "/facts/{fact_id}/decisions",
    operation_id="decideFact",
    summary="Verify, correct, reject, or reopen a fact",
    description=(
        "Records one human decision about a fact and returns it with the fact as it now is. Only "
        "an unverified fact can be verified, corrected, or rejected; only a decided one can be "
        "reopened. A correction and a rejection need a `reason`; a correction carries the whole "
        "content of the new revision (the evidence and the time stay as they are). Send the "
        "review item's `decision_number` as `expected_decision_number`: if someone decided "
        "meanwhile the request is refused with 409 `decision_conflict`, and the same request sent "
        "again after it succeeded is answered with 200 and the decision it made, not applied "
        "twice. "
        "Verified never means clinically true: a reviewer confirmed the fact against the document."
    ),
    status_code=201,
    response_model=DecisionResultResponse,
    responses={
        **problem_responses(404, 409),
        200: {"model": DecisionResultResponse, "description": "The same decision, made earlier"},
    },
)
def decide_fact(
    fact_id: UUID,
    request: DecisionRequest,
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    actor: Annotated[Actor, Depends(get_actor)],
) -> DecisionResultResponse:
    outcome = verification_service.decide(db, actor, fact_id, request)
    if not outcome.created:
        response.status_code = 200
    response.headers["Cache-Control"] = "private, no-store"
    return DecisionResultResponse(
        decision=_decision_response(outcome.decision), fact=fact_response(outcome.fact)
    )


@router.get(
    "/facts/{fact_id}/history",
    operation_id="getFactHistory",
    summary="Every decision and revision of a fact, oldest first",
    description=(
        "Revision 1 is the original as the extraction produced it and is never changed; a later "
        "revision is a reviewer's correction. Each decision names the reviewer, the reason, and "
        "the revision it concerns."
    ),
    response_model=FactHistoryResponse,
    responses=problem_responses(404),
)
def get_fact_history(
    fact_id: UUID, response: Response, db: Annotated[Database, Depends(get_database)]
) -> FactHistoryResponse:
    history = verification_service.history(db, fact_id)
    response.headers["Cache-Control"] = "private, no-store"
    return history_response(history)


@router.get(
    "/review/facts",
    operation_id="listFactsForReview",
    summary="Facts in one verification state, the unverified ones being the review queue",
    description=(
        "Each item is a fact with the document it is from and `reasons` it may deserve a closer "
        "look (the document itself is unsure of it, or of its time). In the queue (`unverified`), "
        "facts with a reason come first, then the rest, each group in the order the facts were "
        "extracted. Other states are listed in extraction order, so a reviewer can find a fact to "
        "reopen. Rejected facts appear here, not in the default fact lists."
    ),
    response_model=ReviewPageResponse,
)
def list_facts_for_review(
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    state: Annotated[VerificationState, Query(description="The state to list")] = "unverified",
    fact_type: Annotated[FactType | None, Query(description="Only facts of this type")] = None,
    purpose: Annotated[SubjectPurposeFilter, Query(description=PURPOSE_FILTER_HELP)] = "research",
    limit: Annotated[int, Query(ge=1, le=MAX_REVIEW_PAGE_SIZE)] = DEFAULT_REVIEW_PAGE_SIZE,
    cursor: str | None = None,
) -> ReviewPageResponse:
    page = fact_service.list_for_review(
        db, state=state, fact_type=fact_type, purpose=purpose, limit=limit, cursor=cursor
    )
    response.headers["Cache-Control"] = "private, no-store"
    return ReviewPageResponse(
        items=[_review_item(entry) for entry in page.items], next_cursor=page.next_cursor
    )


@router.get(
    "/review/facts/{fact_id}",
    operation_id="getFactForReview",
    summary="One fact in any state, with the document it is from",
    description=(
        "The same item the review list returns, for one fact: so a reviewer can open a fact "
        "straight from a link, whatever state it is in. Rejected facts can be read here."
    ),
    response_model=ReviewItemResponse,
    responses=problem_responses(404),
)
def get_fact_for_review(
    fact_id: UUID, response: Response, db: Annotated[Database, Depends(get_database)]
) -> ReviewItemResponse:
    entry = fact_service.get_for_review(db, fact_id)
    response.headers["Cache-Control"] = "private, no-store"
    return _review_item(entry)
