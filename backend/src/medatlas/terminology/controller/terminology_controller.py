"""HTTP boundary for terminology: what is loaded, looking concepts up, and reading mappings.

Controllers stay thin. Loaded systems and concepts are reference data and carry no medical
content. A mapping puts a concept beside a fact's own wording, which is document content, so the
responses that carry mappings are never cached. Deciding a mapping is the `verification` module's
endpoint; asking for a normalization is the `extraction` module's. This module only reads.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel

from medatlas.platform.db import Database
from medatlas.platform.deps import get_database
from medatlas.platform.errors import problem_responses
from medatlas.terminology.service import mapping_service, terminology_service
from medatlas.terminology.type.terminology import (
    ConceptDomain,
    ConceptEntryResponse,
    ConceptPageResponse,
    ConceptResponse,
    ConceptView,
    Mapping,
    MappingPageResponse,
    MappingResponse,
    MappingRunResponse,
    NormalizedQuantityResponse,
    SystemRefResponse,
    TerminologySystemResponse,
)

DEFAULT_CONCEPT_PAGE_SIZE = 50
MAX_CONCEPT_PAGE_SIZE = 100
DEFAULT_MAPPING_PAGE_SIZE = 100
MAX_MAPPING_PAGE_SIZE = 200

router = APIRouter(tags=["terminology"], responses=problem_responses(422))


class TerminologySystemListResponse(BaseModel):
    items: list[TerminologySystemResponse]


def concept_response(concept: ConceptView) -> ConceptResponse:
    return ConceptResponse(
        id=concept.id,
        system=SystemRefResponse(
            code=concept.system.code,
            version=concept.system.version,
            name=concept.system.name,
            kind=concept.system.kind,
        ),
        code=concept.code,
        display=concept.display,
        domain=concept.domain,
    )


def mapping_response(mapping: Mapping) -> MappingResponse:
    """A mapping as the API shows it. It has no decision number: that is on the review item only."""
    return MappingResponse(
        id=mapping.id,
        fact_id=mapping.fact_id,
        fact_type=mapping.fact_type,
        revision_number=mapping.revision_number,
        field=mapping.field,
        source_text=mapping.source_text,
        concept=concept_response(mapping.concept),
        method=mapping.method,
        verification_state=mapping.verification_state,
        created_at=mapping.created_at,
        run=MappingRunResponse(
            run_id=mapping.run.run_id,
            component_name=mapping.run.component_name,
            component_version=mapping.run.component_version,
            provider=mapping.run.provider,
            model=mapping.run.model,
            finished_at=mapping.run.finished_at,
        ),
        quantity=(
            NormalizedQuantityResponse(
                value=mapping.quantity.value,
                unit=mapping.quantity.unit,
                source_value=mapping.quantity.source_value,
                source_unit=mapping.quantity.source_unit,
            )
            if mapping.quantity
            else None
        ),
        current_revision_number=mapping.current_revision_number,
    )


@router.get(
    "/terminology/systems",
    operation_id="listTerminologySystems",
    summary="The coding systems that are loaded",
    description=(
        "Every loaded version of every coding system, with its kind (`local_sample`: codes "
        "invented for MedAtlas, standing for no standard; `external_subset`: some of the codes "
        "of a standard someone else maintains), its licence note, and how many concepts it "
        "holds. Reference data: nothing a model said is in it."
    ),
    response_model=TerminologySystemListResponse,
)
def list_terminology_systems(
    db: Annotated[Database, Depends(get_database)],
) -> TerminologySystemListResponse:
    return TerminologySystemListResponse(
        items=[
            TerminologySystemResponse(
                id=system.id,
                code=system.code,
                version=system.version,
                name=system.name,
                kind=system.kind,
                license_note=system.license_note,
                loaded_at=system.loaded_at,
                concept_count=system.concept_count,
            )
            for system in terminology_service.list_systems(db)
        ]
    )


@router.get(
    "/terminology/concepts",
    operation_id="searchConcepts",
    summary="Look concepts up by code or wording",
    description=(
        "Concepts whose code, display text, or any listed synonym contains `q` (case and "
        "spacing aside), by display text. Without `q`, every concept. This only lists what is "
        "loaded: it chooses nothing and maps nothing."
    ),
    response_model=ConceptPageResponse,
)
def search_concepts(
    db: Annotated[Database, Depends(get_database)],
    q: Annotated[str | None, Query(max_length=100, description="Text to look for")] = None,
    domain: Annotated[
        ConceptDomain | None, Query(description="Only concepts of this domain")
    ] = None,
    system: Annotated[
        str | None,
        Query(max_length=50, description="Only concepts of the system with this code"),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_CONCEPT_PAGE_SIZE)] = DEFAULT_CONCEPT_PAGE_SIZE,
    cursor: str | None = None,
) -> ConceptPageResponse:
    page = terminology_service.search_concepts(
        db, text=q, domain=domain, system_code=system, limit=limit, cursor=cursor
    )
    return ConceptPageResponse(
        items=[
            ConceptEntryResponse(
                concept=concept_response(entry.concept), synonyms=list(entry.synonyms)
            )
            for entry in page.items
        ],
        next_cursor=page.next_cursor,
    )


@router.get(
    "/documents/{document_id}/versions/{version_id}/mappings",
    operation_id="listDocumentVersionMappings",
    summary="The mappings of a version's facts, in the order the facts were extracted",
    description=(
        "For each wording of a fact that was matched to a concept: the fact's own wording, "
        "exactly as stored, the concept, how it was matched (`exact`, `rule`, or "
        "`ai_suggested`), and whether a person has verified or rejected the mapping. A mapping "
        "adds a meaning beside a fact's words and never replaces them. Mappings a reviewer "
        "rejected, and mappings of rejected facts, are left out unless `include_rejected` is "
        "true. A unit mapping may carry `quantity`: the stated number in the canonical unit, "
        "computed on reading and never stored. The wordings are document content."
    ),
    response_model=MappingPageResponse,
    responses=problem_responses(404),
)
def list_document_version_mappings(
    document_id: UUID,
    version_id: UUID,
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    limit: Annotated[int, Query(ge=1, le=MAX_MAPPING_PAGE_SIZE)] = DEFAULT_MAPPING_PAGE_SIZE,
    cursor: str | None = None,
    include_rejected: Annotated[
        bool, Query(description="Also list rejected mappings and those of rejected facts")
    ] = False,
) -> MappingPageResponse:
    page = mapping_service.list_version_mappings(
        db,
        document_id,
        version_id,
        limit=limit,
        cursor=cursor,
        include_rejected=include_rejected,
    )
    response.headers["Cache-Control"] = "private, no-store"  # document wording: never cached
    return MappingPageResponse(
        items=[mapping_response(mapping) for mapping in page.items], next_cursor=page.next_cursor
    )


@router.get(
    "/facts/{fact_id}/mappings",
    operation_id="listFactMappings",
    summary="Every mapping of one fact, of every revision, latest revision first",
    description=(
        "A mapping belongs to the revision of the fact whose wording it was made for. A fact "
        "corrected after it was normalized keeps the mappings of its earlier revisions; "
        "`revision_number` and `source_text` say which words each is about."
    ),
    response_model=list[MappingResponse],
    responses=problem_responses(404),
)
def list_fact_mappings(
    fact_id: UUID, response: Response, db: Annotated[Database, Depends(get_database)]
) -> list[MappingResponse]:
    response.headers["Cache-Control"] = "private, no-store"
    return [
        mapping_response(mapping) for mapping in mapping_service.list_fact_mappings(db, fact_id)
    ]
