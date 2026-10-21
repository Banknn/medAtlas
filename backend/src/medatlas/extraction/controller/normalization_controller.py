"""HTTP boundary for starting a normalization.

It lives in the `extraction` module beside the endpoint that starts an extraction, for the same
reason: normalizing calls the fact and terminology services, and a fact or terminology endpoint
that called normalization would make the modules depend on each other (docs/ARCHITECTURE.md
section 4). The resource path is still the version's.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from medatlas.extraction.service import normalization_service
from medatlas.platform.config import Settings
from medatlas.platform.db import Database
from medatlas.platform.deps import get_database, get_settings
from medatlas.platform.errors import problem_responses
from medatlas.processing.type.run import ProcessingRunResponse

router = APIRouter(prefix="/documents", tags=["extraction"], responses=problem_responses(422))


@router.post(
    "/{document_id}/versions/{version_id}/normalize",
    operation_id="startDocumentVersionNormalization",
    summary="Match the wordings of a version's facts to standard concepts (in the background)",
    description=(
        "Queues a normalization of the version's facts and returns the run with 202; the worker "
        "does it, so poll the run (`getProcessingRun`). Each wording that a loaded concept "
        "matches exactly, or through a synonym the terminology file lists, is mapped without a "
        "model. A wording that matches nothing is put to a model, which may only choose from "
        "the concepts it is shown; a code it makes up is discarded and counted. Every mapping "
        "starts unverified and adds a meaning beside the fact's own words, never replacing "
        "them. A wording that already has a mapping is left alone. If the same normalization "
        "(same provider and model) is already queued, running, or done, that run is returned "
        "instead: with 202 while unfinished and 200 once it has succeeded. Refused with 409 if "
        "no terminology is loaded (`terminology_not_loaded`), the document has no subject "
        "(`subject_required`), or the version has no facts (`facts_required`)."
    ),
    status_code=202,
    response_model=ProcessingRunResponse,
    responses={
        **problem_responses(404, 409, 503),
        200: {"model": ProcessingRunResponse, "description": "Already normalized"},
    },
)
def start_document_version_normalization(
    document_id: UUID,
    version_id: UUID,
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProcessingRunResponse:
    started = normalization_service.start_normalize(
        db,
        document_id,
        version_id,
        provider=settings.ai_provider,
        model=settings.ai_run_model,
    )
    if started.run.status == "succeeded":
        response.status_code = 200
    return ProcessingRunResponse.from_run(started.run)
