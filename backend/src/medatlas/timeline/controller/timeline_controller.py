"""HTTP boundary for the timeline: read-only, one subject.

Responses carry facts (document quotes included), so they are never cached.
"""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from medatlas.fact.controller.fact_controller import fact_response
from medatlas.fact.type.fact import FactType, VerificationState
from medatlas.platform.db import Database
from medatlas.platform.deps import get_database
from medatlas.platform.errors import problem_responses
from medatlas.timeline.service import timeline_service
from medatlas.timeline.type.timeline import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    TimelineDocumentResponse,
    TimelineItemResponse,
    TimelinePlacementResponse,
    TimelineResponse,
)

router = APIRouter(tags=["timeline"], responses=problem_responses(422))


@router.get(
    "/subjects/{subject_id}/timeline",
    operation_id="getSubjectTimeline",
    summary="A subject's facts in the order of the time each says it happened",
    description=(
        "Every fact of the subject that matches the filters, dated facts first in time order and "
        "then the facts with no place on the line, each saying why (`not_stated`: the document "
        "gives no time; `unresolved`: it gives words that could not be placed; `not_read`: this "
        "kind of fact, a condition, is not read for a time). A dated fact carries the precision "
        "of its date: a year is a whole year, never a made-up day. Facts a reviewer rejected are "
        "left out unless `verification_state` names `rejected`. A date range keeps the dated "
        "facts whose stated period overlaps it (a period with no stated end is treated as "
        "continuing after its start, because the document does not say it ended) and does "
        "not apply to undated facts. The order says when documents state things happened. It "
        "says nothing about cause, and nothing about care."
    ),
    response_model=TimelineResponse,
    responses=problem_responses(404),
)
def get_subject_timeline(
    subject_id: UUID,
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    fact_type: Annotated[
        list[FactType] | None,
        Query(description="Only facts of these types (repeat the parameter); all by default"),
    ] = None,
    verification_state: Annotated[
        list[VerificationState] | None,
        Query(
            description="Only facts in these states (repeat the parameter); "
            "everything but rejected by default"
        ),
    ] = None,
    date_from: Annotated[
        date | None, Query(description="Keep dated facts whose period ends on or after this day")
    ] = None,
    date_to: Annotated[
        date | None, Query(description="Keep dated facts whose period starts on or before this day")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
) -> TimelineResponse:
    timeline = timeline_service.get_timeline(
        db,
        subject_id,
        fact_types=fact_type,
        states=verification_state,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
    )
    response.headers["Cache-Control"] = "private, no-store"  # medical content: never cached
    return TimelineResponse(
        subject_id=timeline.subject_id,
        items=[
            TimelineItemResponse(
                placement=TimelinePlacementResponse(
                    kind=item.placement, undated_reason=item.undated_reason
                ),
                document=TimelineDocumentResponse(
                    document_id=item.entry.context.document_id,
                    version_id=item.entry.context.version_id,
                    file_name=item.entry.context.file_name,
                    document_type=item.entry.context.document_type,
                ),
                fact=fact_response(item.entry.fact),
            )
            for item in timeline.entries
        ],
        total=timeline.total,
        truncated=timeline.total > len(timeline.entries),
    )
