"""HTTP boundary for facts: read-only in this milestone.

Every fact is returned with its origin, verification state, and certainty, and with the evidence
that supports it, because the API cannot show a fact stripped of what it is (ARCHITECTURE
section 4). Responses carry document text (quotes and their segments), so they are never cached.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import (
    Fact,
    FactEvidenceResponse,
    FactPageResponse,
    FactProducerResponse,
    FactResponse,
)
from medatlas.platform.db import Database
from medatlas.platform.deps import get_database
from medatlas.platform.errors import problem_responses

DEFAULT_FACT_PAGE_SIZE = 100
MAX_FACT_PAGE_SIZE = 200

router = APIRouter(tags=["facts"], responses=problem_responses(422))


def _fact_response(fact: Fact) -> FactResponse:
    return FactResponse(
        id=fact.id,
        subject_id=fact.subject_id,
        fact_type=fact.fact_type,
        origin=fact.origin,
        verification_state=fact.verification_state,
        certainty=fact.certainty,
        polarity=fact.polarity,
        experiencer=fact.experiencer,
        modality=fact.modality,
        condition_text=fact.condition_text,
        revision_number=fact.revision_number,
        created_at=fact.created_at,
        producer=FactProducerResponse(
            run_id=fact.producer.run_id,
            component_name=fact.producer.component_name,
            component_version=fact.producer.component_version,
            provider=fact.producer.provider,
            model=fact.producer.model,
            finished_at=fact.producer.finished_at,
        ),
        evidence=[
            FactEvidenceResponse(
                id=e.id,
                role=e.role,
                processing_run_id=e.processing_run_id,
                segment_id=e.segment_id,
                segment_path=e.segment_path,
                parse_run_id=e.parse_run_id,
                start_offset=e.start_offset,
                end_offset=e.end_offset,
                quote=e.quote,
                segment_text=e.segment_text,
            )
            for e in fact.evidence
        ],
    )


@router.get(
    "/documents/{document_id}/versions/{version_id}/facts",
    operation_id="listDocumentVersionFacts",
    summary="The facts extracted from a version, in the order they were extracted",
    description=(
        "Facts with evidence in this version, each with its origin, verification state, "
        "certainty, assertion attributes, the run that produced it, and the quotes that support "
        "it. All of them are AI-extracted and unverified in this version of MedAtlas. The quotes "
        "are document content."
    ),
    response_model=FactPageResponse,
    responses=problem_responses(404),
)
def list_document_version_facts(
    document_id: UUID,
    version_id: UUID,
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    limit: Annotated[int, Query(ge=1, le=MAX_FACT_PAGE_SIZE)] = DEFAULT_FACT_PAGE_SIZE,
    cursor: str | None = None,
) -> FactPageResponse:
    page = fact_service.list_facts_for_version(
        db, document_id, version_id, limit=limit, cursor=cursor
    )
    response.headers["Cache-Control"] = "private, no-store"  # medical content: never cached
    return FactPageResponse(
        items=[_fact_response(fact) for fact in page.items], next_cursor=page.next_cursor
    )


@router.get(
    "/facts/{fact_id}",
    operation_id="getFact",
    summary="One fact with all of its evidence",
    response_model=FactResponse,
    responses=problem_responses(404),
)
def get_fact(
    fact_id: UUID, response: Response, db: Annotated[Database, Depends(get_database)]
) -> FactResponse:
    fact = fact_service.get_fact(db, fact_id)
    response.headers["Cache-Control"] = "private, no-store"
    return _fact_response(fact)
