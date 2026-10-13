"""Asking for an extraction (the API action), without doing it.

A request only queues a run: nothing is sent to a model in the request. The worker later runs the
stage (extract_stage.py). The checks that must hold before any work is queued are here, and the
stage re-checks the ones that cannot change under it.
"""

from uuid import UUID

from medatlas.ai.service import prompt_service
from medatlas.document.service import version_source_service
from medatlas.extraction.service.prompt import EXTRACT_CONDITIONS_V1
from medatlas.extraction.type.extraction import COMPONENT_NAME, COMPONENT_VERSION
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.processing.service import run_service
from medatlas.processing.type.run import EnqueuedRun

STAGE = "extract"


def start_extract(
    db: Database,
    document_id: UUID,
    version_id: UUID,
    *,
    provider: str,
    model: str | None,
) -> EnqueuedRun:
    """Queue an extraction of a version's latest parse with the configured provider and model.

    Refused, with nothing queued, if no model is configured, the document has no subject (facts
    require one, ADR-0005), or the version has not been parsed. If the same extraction (same parse,
    provider, and model) is already queued, running, or done, that run is returned instead.
    """
    if model is None:
        raise AppError(
            "provider_not_configured", "No AI model is configured for extraction", status_code=503
        )
    with db.transaction() as conn:
        # Locking the document serialises concurrent requests, so two cannot both queue a run.
        source = version_source_service.lock_version_source(conn, document_id, version_id)
        if source.subject_id is None:
            raise AppError(
                "subject_required",
                "Extraction needs a document that is assigned to a subject",
                status_code=409,
            )
        if source.latest_parse is None:
            raise AppError(
                "parse_required",
                "The version must be parsed before it is extracted",
                status_code=409,
            )
        prompt = prompt_service.register(conn, EXTRACT_CONDITIONS_V1)
        return run_service.enqueue(
            conn,
            stage=STAGE,
            document_version_id=version_id,
            component_name=COMPONENT_NAME,
            component_version=COMPONENT_VERSION,
            parent_run_id=source.latest_parse.id,
            prompt_version_id=prompt.id,
            provider=provider,
            model=model,
        )
