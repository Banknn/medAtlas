"""HTTP boundary for subjects: parse the request, call the service, map the result to a response."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from medatlas.platform.db import Database
from medatlas.platform.deps import get_database
from medatlas.platform.errors import problem_responses
from medatlas.platform.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from medatlas.platform.purpose import PURPOSE_FILTER_HELP, SubjectPurposeFilter
from medatlas.subject.service import subject_service
from medatlas.subject.type.subject import (
    CreateSubjectRequest,
    PartialDateModel,
    Subject,
    SubjectPageResponse,
    SubjectResponse,
)

router = APIRouter(prefix="/subjects", tags=["subjects"], responses=problem_responses(422))


def to_response(subject: Subject) -> SubjectResponse:
    birth_date = subject.birth_date
    return SubjectResponse(
        id=subject.id,
        display_label=subject.display_label,
        is_synthetic=subject.is_synthetic,
        purpose="evaluation" if subject.purpose == "evaluation" else "research",
        recorded_sex=subject.recorded_sex,
        birth_date=(
            PartialDateModel(value=birth_date.to_text(), precision=birth_date.precision)
            if birth_date
            else None
        ),
        synthetic_batch_id=subject.synthetic_batch_id,
        created_at=subject.created_at,
    )


@router.post(
    "",
    operation_id="createSubject",
    summary="Create a synthetic subject",
    status_code=201,
    response_model=SubjectResponse,
)
def create_subject(
    body: CreateSubjectRequest, db: Annotated[Database, Depends(get_database)]
) -> SubjectResponse:
    subject = subject_service.create_subject(
        db,
        display_label=body.display_label,
        recorded_sex=body.recorded_sex,
        birth_date_text=body.birth_date.value if body.birth_date else None,
        birth_date_precision=body.birth_date.precision if body.birth_date else None,
    )
    return to_response(subject)


@router.get(
    "",
    operation_id="listSubjects",
    summary="List subjects, newest first",
    description=(
        "Research subjects unless `purpose` says otherwise. Naming a generated batch lists that "
        "batch's subjects, whatever their purpose."
    ),
    response_model=SubjectPageResponse,
)
def list_subjects(
    db: Annotated[Database, Depends(get_database)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    cursor: str | None = None,
    purpose: Annotated[SubjectPurposeFilter, Query(description=PURPOSE_FILTER_HELP)] = "research",
    synthetic_batch_id: Annotated[
        UUID | None, Query(description="Only the subjects of this generated batch")
    ] = None,
) -> SubjectPageResponse:
    page = subject_service.list_subjects(
        db, limit, cursor, purpose=purpose, synthetic_batch_id=synthetic_batch_id
    )
    return SubjectPageResponse(
        items=[to_response(subject) for subject in page.items], next_cursor=page.next_cursor
    )


@router.get(
    "/{subject_id}",
    operation_id="getSubject",
    summary="Get one subject",
    response_model=SubjectResponse,
    responses=problem_responses(404),
)
def get_subject(
    subject_id: UUID, db: Annotated[Database, Depends(get_database)]
) -> SubjectResponse:
    return to_response(subject_service.get_subject(db, subject_id))
