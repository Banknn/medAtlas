"""HTTP boundary for generated synthetic batches (ADR-0023).

There is no access control until M19, so this endpoint is bounded instead: a request may ask for at
most `API_MAX_SUBJECTS` subjects of at most `API_MAX_DOCUMENTS_PER_SUBJECT` documents, the same
request always makes the same batch (so repeating it adds nothing), and the command line is the
way to make more. The request names a seed and numbers; it carries no text, and neither does the
response.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from medatlas.document.client.blob_store import BlobStore
from medatlas.platform.actor import Actor, get_actor
from medatlas.platform.config import Settings
from medatlas.platform.db import Database
from medatlas.platform.deps import get_database, get_settings
from medatlas.platform.errors import problem_responses
from medatlas.platform.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from medatlas.synthetic.service import batch_service
from medatlas.synthetic.type.generator import (
    API_MAX_SUBJECTS,
    GenerationParameters,
)
from medatlas.synthetic.type.synthetic import (
    BatchSummary,
    CreateSyntheticBatchRequest,
    SyntheticBatchPageResponse,
    SyntheticBatchResponse,
)

router = APIRouter(prefix="/synthetic", tags=["synthetic"], responses=problem_responses(422))


def get_blob_store(request: Request) -> BlobStore:
    store: BlobStore = request.app.state.blob_store
    return store


def to_response(summary: BatchSummary) -> SyntheticBatchResponse:
    batch = summary.batch
    return SyntheticBatchResponse(
        id=batch.id,
        label=batch.label,
        source=batch.source,
        purpose=batch.purpose,
        created_at=batch.created_at,
        generator=batch.generator,
        generator_version=batch.generator_version,
        seed=batch.seed,
        subject_count=batch.subject_count,
        documents_per_subject=batch.documents_per_subject,
        noise_level=batch.noise_level,
        dataset_hash=batch.dataset_hash,
        subjects=summary.subjects,
        documents=summary.documents,
        complete=summary.complete,
    )


@router.post(
    "/batches",
    operation_id="createSyntheticBatch",
    summary="Generate a batch of synthetic subjects and documents",
    description=(
        f"Makes up to {API_MAX_SUBJECTS} invented subjects with invented documents, "
        "deterministically: the same seed and settings always make the same batch, so asking "
        "again adds nothing "
        "(`200`) unless an earlier request stopped part-way, in which case it finishes the batch. "
        "A new batch answers `201`. Subjects of an `evaluation` batch are kept out of the usual "
        "lists. The documents say they are synthetic; none is a real record."
    ),
    status_code=201,
    response_model=SyntheticBatchResponse,
    responses=problem_responses(409, 413, 415, 500),
)
def create_batch(
    body: CreateSyntheticBatchRequest,
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    store: Annotated[BlobStore, Depends(get_blob_store)],
    settings: Annotated[Settings, Depends(get_settings)],
    actor: Annotated[Actor, Depends(get_actor)],
) -> SyntheticBatchResponse:
    result = batch_service.generate_batch(
        db,
        store,
        actor,
        GenerationParameters(
            seed=body.seed,
            subjects=body.subjects,
            documents_per_subject=body.documents_per_subject,
            noise_level=body.noise_level,
            purpose=body.purpose,
        ),
        max_bytes=settings.max_upload_bytes,
        max_subjects=API_MAX_SUBJECTS,
    )
    if not result.loaded:
        response.status_code = 200
    return to_response(batch_service.get_batch(db, result.batch.id))


@router.get(
    "/batches",
    operation_id="listSyntheticBatches",
    summary="List synthetic batches, newest first",
    description="Every batch, hand-authored or generated, with how much of it exists.",
    response_model=SyntheticBatchPageResponse,
)
def list_batches(
    db: Annotated[Database, Depends(get_database)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    cursor: str | None = None,
) -> SyntheticBatchPageResponse:
    page = batch_service.list_batches(db, limit, cursor)
    return SyntheticBatchPageResponse(
        items=[to_response(item) for item in page.items], next_cursor=page.next_cursor
    )


@router.get(
    "/batches/{batch_id}",
    operation_id="getSyntheticBatch",
    summary="Get one synthetic batch",
    response_model=SyntheticBatchResponse,
    responses=problem_responses(404),
)
def get_batch(
    batch_id: UUID, db: Annotated[Database, Depends(get_database)]
) -> SyntheticBatchResponse:
    return to_response(batch_service.get_batch(db, batch_id))
