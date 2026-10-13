"""HTTP boundary for starting an extraction.

It lives in the `extraction` module rather than `document` because extraction calls the document
services; a document endpoint that called extraction would make the two depend on each other
(docs/ARCHITECTURE.md section 4). The resource path is still the version's.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from medatlas.extraction.service import extraction_service
from medatlas.platform.config import Settings
from medatlas.platform.db import Database
from medatlas.platform.deps import get_database, get_settings
from medatlas.platform.errors import problem_responses
from medatlas.processing.type.run import ProcessingRunResponse

router = APIRouter(prefix="/documents", tags=["extraction"], responses=problem_responses(422))


@router.post(
    "/{document_id}/versions/{version_id}/extract",
    operation_id="startDocumentVersionExtraction",
    summary="Extract the conditions a parsed version mentions (in the background)",
    description=(
        "Queues an extraction of the version's latest parse and returns the run with 202; the "
        "worker does it, so poll the run (`getProcessingRun`). The result is unverified, "
        "AI-extracted facts, never confirmed facts. If the same extraction (same parse, provider, "
        "and model) is already queued, running, or done, that run is returned instead: with 202 "
        "while unfinished and 200 once it has succeeded. Refused with 409 if the document has no "
        "subject (`subject_required`) or the version has not been parsed (`parse_required`)."
    ),
    status_code=202,
    response_model=ProcessingRunResponse,
    responses={
        **problem_responses(404, 409, 503),
        200: {"model": ProcessingRunResponse, "description": "Already extracted"},
    },
)
def start_document_version_extraction(
    document_id: UUID,
    version_id: UUID,
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProcessingRunResponse:
    started = extraction_service.start_extract(
        db,
        document_id,
        version_id,
        provider=settings.ai_provider,
        model=settings.ai_run_model,
    )
    if started.run.status == "succeeded":
        response.status_code = 200
    return ProcessingRunResponse.from_run(started.run)
