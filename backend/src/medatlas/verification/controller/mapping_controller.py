"""HTTP boundary for deciding mappings and for the mapping review list.

The same shape as the controller for facts (ADR-0018), for a second kind of target (ADR-0020). It
stays thin: it parses the request, takes the actor from the request context, calls one service
method, and maps the result. Responses carry the fact's own wording and the reviewer's words, so
they are never cached.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from medatlas.fact.controller.fact_controller import fact_response
from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import MappableField
from medatlas.platform.actor import Actor, get_actor
from medatlas.platform.db import Database
from medatlas.platform.deps import get_database
from medatlas.platform.errors import problem_responses
from medatlas.platform.purpose import PURPOSE_FILTER_HELP, SubjectPurposeFilter
from medatlas.terminology.controller.terminology_controller import mapping_response
from medatlas.terminology.service import mapping_service
from medatlas.terminology.type.terminology import MappingReviewEntry, MappingState
from medatlas.verification.service import mapping_decision_service
from medatlas.verification.type.mapping_decision import (
    MappingDecision,
    MappingDecisionRequest,
    MappingDecisionResponse,
    MappingDecisionResultResponse,
    MappingHistoryResponse,
    MappingReviewDetailResponse,
    MappingReviewItemResponse,
    MappingReviewPageResponse,
)
from medatlas.verification.type.verification import ReviewDocumentResponse, ReviewPromptResponse

DEFAULT_REVIEW_PAGE_SIZE = 25
MAX_REVIEW_PAGE_SIZE = 100

router = APIRouter(tags=["verification"], responses=problem_responses(422))


def _decision_response(decision: MappingDecision) -> MappingDecisionResponse:
    return MappingDecisionResponse(
        id=decision.id,
        mapping_id=decision.mapping_id,
        decision_number=decision.decision_number,
        decision=decision.decision,
        from_state=decision.from_state,
        to_state=decision.to_state,
        reviewer_id=decision.reviewer_id,
        reviewer_label=decision.reviewer_label,
        reason=decision.reason,
        decided_at=decision.decided_at,
    )


def _item_parts(entry: MappingReviewEntry) -> dict[str, object]:
    context = entry.context
    prompt = (
        ReviewPromptResponse(name=context.prompt_name, version=context.prompt_version)
        if context.prompt_name is not None and context.prompt_version is not None
        else None
    )
    return {
        "mapping": mapping_response(entry.mapping),
        "decision_number": entry.mapping.decision_number,
        "document": ReviewDocumentResponse.model_validate(
            {
                "document_id": context.document_id,
                "version_id": context.version_id,
                "file_name": context.file_name,
                "document_type": context.document_type,  # a name stored by the database
                "subject_label": context.subject_label,
            }
        ),
        "prompt": prompt,
    }


@router.post(
    "/mappings/{mapping_id}/decisions",
    operation_id="decideMapping",
    summary="Verify, reject, or reopen a mapping",
    description=(
        "Records one human decision about a mapping and returns it with the mapping as it now "
        "is. Only an unverified mapping can be verified or rejected; only a decided one can be "
        "reopened. A rejection needs a `reason`. A mapping is not corrected: if the concept is "
        "wrong, reject it. Send the review item's `decision_number` as "
        "`expected_decision_number`: if someone decided meanwhile the request is refused with "
        "409 `decision_conflict`, and the same request sent again after it succeeded is answered "
        "with 200 and the decision it made, not applied twice. Verified means a reviewer "
        "confirmed that the concept fits the fact's wording in the document; it never means the "
        "statement is true."
    ),
    status_code=201,
    response_model=MappingDecisionResultResponse,
    responses={
        **problem_responses(404, 409),
        200: {
            "model": MappingDecisionResultResponse,
            "description": "The same decision, made earlier",
        },
    },
)
def decide_mapping(
    mapping_id: UUID,
    request: MappingDecisionRequest,
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    actor: Annotated[Actor, Depends(get_actor)],
) -> MappingDecisionResultResponse:
    outcome = mapping_decision_service.decide(db, actor, mapping_id, request)
    if not outcome.created:
        response.status_code = 200
    response.headers["Cache-Control"] = "private, no-store"
    return MappingDecisionResultResponse(
        decision=_decision_response(outcome.decision), mapping=mapping_response(outcome.mapping)
    )


@router.get(
    "/mappings/{mapping_id}/history",
    operation_id="getMappingHistory",
    summary="Every decision about a mapping, oldest first",
    response_model=MappingHistoryResponse,
    responses=problem_responses(404),
)
def get_mapping_history(
    mapping_id: UUID, response: Response, db: Annotated[Database, Depends(get_database)]
) -> MappingHistoryResponse:
    decisions = mapping_decision_service.history(db, mapping_id)
    response.headers["Cache-Control"] = "private, no-store"
    return MappingHistoryResponse(decisions=[_decision_response(d) for d in decisions])


@router.get(
    "/review/mappings",
    operation_id="listMappingsForReview",
    summary="Mappings in one verification state, the unverified ones being the review queue",
    description=(
        "Each item is a mapping with the document its fact is from. In the queue (`unverified`), "
        "what a model suggested comes first, then what a listed synonym matched, then what "
        "matched a concept's own display text; each group in the order the mappings were made. "
        "The method is shown with each item, so the order can always be explained. Other states "
        "are listed in the order the mappings were made, so a reviewer can find one to reopen. "
        "Rejected mappings appear here, not in the default mapping lists."
    ),
    response_model=MappingReviewPageResponse,
)
def list_mappings_for_review(
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    state: Annotated[MappingState, Query(description="The state to list")] = "unverified",
    field: Annotated[
        MappableField | None, Query(description="Only mappings of this wording")
    ] = None,
    purpose: Annotated[SubjectPurposeFilter, Query(description=PURPOSE_FILTER_HELP)] = "research",
    limit: Annotated[int, Query(ge=1, le=MAX_REVIEW_PAGE_SIZE)] = DEFAULT_REVIEW_PAGE_SIZE,
    cursor: str | None = None,
) -> MappingReviewPageResponse:
    page = mapping_service.list_for_review(
        db, state=state, field=field, purpose=purpose, limit=limit, cursor=cursor
    )
    response.headers["Cache-Control"] = "private, no-store"
    return MappingReviewPageResponse(
        items=[MappingReviewItemResponse.model_validate(_item_parts(e)) for e in page.items],
        next_cursor=page.next_cursor,
    )


@router.get(
    "/review/mappings/{mapping_id}",
    operation_id="getMappingForReview",
    summary="One mapping in any state, with the fact and the words it came from",
    description=(
        "The item the review list returns, for one mapping, plus the fact it is about with its "
        "evidence: the quoted words in the document that a reviewer compares the concept with."
    ),
    response_model=MappingReviewDetailResponse,
    responses=problem_responses(404),
)
def get_mapping_for_review(
    mapping_id: UUID, response: Response, db: Annotated[Database, Depends(get_database)]
) -> MappingReviewDetailResponse:
    entry = mapping_service.get_for_review(db, mapping_id)
    fact = fact_service.get_fact(db, entry.mapping.fact_id)
    response.headers["Cache-Control"] = "private, no-store"
    return MappingReviewDetailResponse.model_validate(
        {**_item_parts(entry), "fact": fact_response(fact)}
    )
