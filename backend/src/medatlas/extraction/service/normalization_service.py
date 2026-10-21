"""Asking for a normalization (the API action), without doing it.

A request only queues a run: nothing is sent to a model in the request. The worker later runs the
stage (normalize_stage.py). The checks that must hold before any work is queued are here, and the
stage re-checks the ones that cannot change under it.
"""

from uuid import UUID

from medatlas.ai.service import prompt_service
from medatlas.document.service import version_source_service
from medatlas.extraction.service.normalize_prompt import SUGGEST_CONCEPTS_V1
from medatlas.extraction.type.normalization import COMPONENT_NAME, component_version
from medatlas.fact.service import fact_service
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.processing.service import run_service
from medatlas.processing.type.run import EnqueuedRun
from medatlas.terminology.service import terminology_service

STAGE = "normalize"


def start_normalize(
    db: Database,
    document_id: UUID,
    version_id: UUID,
    *,
    provider: str,
    model: str | None,
) -> EnqueuedRun:
    """Queue a normalization of a version's facts with the configured provider and model.

    Refused, with nothing queued, if no model is configured, no terminology is loaded, the document
    has no subject (facts require one, ADR-0005), or the version has no facts to normalize. If the
    same normalization (same provider and model) is already queued, running, or done, that run is
    returned instead. "The same" includes the terminology loaded and the wordings the facts have
    now, so asking again after loading more or after a fact was corrected is new work.
    """
    if model is None:
        raise AppError(
            "provider_not_configured",
            "No AI model is configured for normalization",
            status_code=503,
        )
    if not terminology_service.has_terminology(db):
        raise AppError(
            "terminology_not_loaded",
            "No terminology is loaded; load it before normalizing",
            status_code=409,
        )
    with db.transaction() as conn:
        # Locking the document serialises concurrent requests, so two cannot both queue a run.
        source = version_source_service.lock_version_source(conn, document_id, version_id)
        if source.subject_id is None:
            raise AppError(
                "subject_required",
                "Normalization needs a document that is assigned to a subject",
                status_code=409,
            )
        if not fact_service.version_has_facts(conn, version_id):
            raise AppError(
                "facts_required",
                "The version has no facts to normalize; extract it first",
                status_code=409,
            )
        prompt = prompt_service.register(conn, SUGGEST_CONCEPTS_V1)
        return run_service.enqueue(
            conn,
            stage=STAGE,
            document_version_id=version_id,
            component_name=COMPONENT_NAME,
            component_version=component_version(
                terminology_service.fingerprint(db),
                fact_service.mappable_fingerprint(db, version_id),
            ),
            prompt_version_id=prompt.id,
            provider=provider,
            model=model,
        )
