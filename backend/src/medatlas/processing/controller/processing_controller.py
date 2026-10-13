"""HTTP boundary for processing runs: read-only status of the work the worker does.

Starting a run belongs to the module whose entity is acted on (for example "parse this version" is a
`document` endpoint); this controller only reports runs, whatever stage they belong to.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from medatlas.platform.db import Database
from medatlas.platform.deps import get_database
from medatlas.platform.errors import problem_responses
from medatlas.platform.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from medatlas.processing.service import run_service
from medatlas.processing.type.run import (
    ProcessingRunPageResponse,
    ProcessingRunResponse,
    RunStage,
)

router = APIRouter(prefix="/processing-runs", tags=["processing"], responses=problem_responses(422))


@router.get(
    "",
    operation_id="listProcessingRuns",
    summary="List processing runs, newest first",
    description=(
        "A run is one attempt at one stage. Filter by `document_version_id` to see the history of "
        "work done on a version. A run's `error_code`, when it failed, is the whole error."
    ),
    response_model=ProcessingRunPageResponse,
)
def list_processing_runs(
    db: Annotated[Database, Depends(get_database)],
    document_version_id: UUID | None = None,
    stage: RunStage | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    cursor: str | None = None,
) -> ProcessingRunPageResponse:
    page = run_service.list_runs(
        db, limit=limit, cursor=cursor, document_version_id=document_version_id, stage=stage
    )
    return ProcessingRunPageResponse(
        items=[ProcessingRunResponse.from_run(run) for run in page.items],
        next_cursor=page.next_cursor,
    )


@router.get(
    "/{run_id}",
    operation_id="getProcessingRun",
    summary="Get one processing run",
    response_model=ProcessingRunResponse,
    responses=problem_responses(404),
)
def get_processing_run(
    run_id: UUID, db: Annotated[Database, Depends(get_database)]
) -> ProcessingRunResponse:
    return ProcessingRunResponse.from_run(run_service.get_run(db, run_id))
