"""HTTP boundary for facts: read-only. A fact changes only through a verification decision.

Every fact is returned with its origin, verification state, and certainty, and with the evidence
that supports it, because the API cannot show a fact stripped of what it is (ARCHITECTURE
section 4). Responses carry document text (quotes and their segments), so they are never cached.
Deciding a fact is the `verification` module's endpoint; this module only reads.
"""

from datetime import date, datetime
from typing import Annotated, TypedDict
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import (
    Certainty,
    ConditionContent,
    ConditionFactResponse,
    DatePrecision,
    EventContent,
    EventFactResponse,
    Experiencer,
    Fact,
    FactEvidenceResponse,
    FactPageResponse,
    FactProducerResponse,
    FactResponse,
    FactType,
    MedicationContent,
    MedicationStatementFactResponse,
    Modality,
    ObservationContent,
    ObservationFactResponse,
    Origin,
    Polarity,
    ProcedureContent,
    ProcedureFactResponse,
    Temporal,
    TemporalDateResponse,
    TemporalResponse,
    VerificationState,
)
from medatlas.platform.db import Database
from medatlas.platform.deps import get_database
from medatlas.platform.errors import problem_responses

DEFAULT_FACT_PAGE_SIZE = 100
MAX_FACT_PAGE_SIZE = 200

router = APIRouter(tags=["facts"], responses=problem_responses(422))


def _date_response(value: date, precision: DatePrecision) -> TemporalDateResponse:
    """A clinical date at its precision: a year is `2024`, never a made-up January 1st."""
    if precision == "year":
        text = f"{value.year:04d}"
    elif precision == "month":
        text = f"{value.year:04d}-{value.month:02d}"
    else:
        text = value.isoformat()
    return TemporalDateResponse(value=text, precision=precision)


def _temporal_response(temporal: Temporal) -> TemporalResponse:
    precision = temporal.precision
    return TemporalResponse(
        basis=temporal.basis,
        certainty=temporal.certainty,
        phrase=temporal.phrase,
        phrase_evidence_id=temporal.phrase_evidence_id,
        start=_date_response(temporal.start, precision) if temporal.start and precision else None,
        end=_date_response(temporal.end, precision) if temporal.end and precision else None,
        precision=precision,
        anchor=(
            _date_response(temporal.anchor_start, temporal.anchor_precision)
            if temporal.anchor_start and temporal.anchor_precision
            else None
        ),
        resolver_version=temporal.resolver_version,
    )


class _Common(TypedDict):
    """What every fact response carries, whatever its type."""

    id: UUID
    subject_id: UUID
    origin: Origin
    verification_state: VerificationState
    certainty: Certainty
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    revision_number: int
    created_at: datetime
    producer: FactProducerResponse
    evidence: list[FactEvidenceResponse]


def fact_response(fact: Fact) -> FactResponse:
    base = _Common(
        id=fact.id,
        subject_id=fact.subject_id,
        origin=fact.origin,
        verification_state=fact.verification_state,
        certainty=fact.certainty,
        polarity=fact.polarity,
        experiencer=fact.experiencer,
        modality=fact.modality,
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
    content = fact.content
    if isinstance(content, ConditionContent):
        return ConditionFactResponse(
            **base, fact_type="condition", condition_text=content.condition_text
        )
    assert fact.temporal is not None  # noqa: S101  (the repo refuses a fact without its time)
    temporal = _temporal_response(fact.temporal)
    if isinstance(content, ObservationContent):
        return ObservationFactResponse(
            **base,
            fact_type="observation",
            name=content.name,
            value_text=content.value_text,
            value_numeric=(
                format(content.value_numeric, "f") if content.value_numeric is not None else None
            ),
            unit=content.unit,
            reference_range=content.reference_range,
            flag=content.flag,
            temporal=temporal,
        )
    if isinstance(content, ProcedureContent):
        return ProcedureFactResponse(
            **base, fact_type="procedure", procedure_text=content.procedure_text, temporal=temporal
        )
    if isinstance(content, EventContent):
        return EventFactResponse(
            **base, fact_type="event", event_text=content.event_text, temporal=temporal
        )
    assert isinstance(content, MedicationContent)  # noqa: S101  (the union has no other member)
    return MedicationStatementFactResponse(
        **base,
        fact_type="medication_statement",
        substance=content.substance,
        dose=content.dose,
        route=content.route,
        frequency=content.frequency,
        status=content.status,
        status_text=content.status_text,
        temporal=temporal,
    )


@router.get(
    "/documents/{document_id}/versions/{version_id}/facts",
    operation_id="listDocumentVersionFacts",
    summary="The facts extracted from a version, in the order they were extracted",
    description=(
        "Facts with evidence in this version: conditions, observations, medication "
        "statements, procedures, and events, each with its origin, verification state, "
        "certainty, assertion attributes, the run that produced it, and the quotes that support "
        "it. Every kind but a condition also carries its time and how it was obtained. All of "
        "them are AI-extracted; a person may have verified, corrected, or rejected one. "
        "Rejected facts are left out unless `include_rejected` is true. A medication statement "
        "or a planned procedure is information from a document, never an order. The quotes are "
        "document content."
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
    fact_type: Annotated[FactType | None, Query(description="Only facts of this type")] = None,
    include_rejected: Annotated[
        bool, Query(description="Also list facts a reviewer rejected (hidden by default)")
    ] = False,
) -> FactPageResponse:
    page = fact_service.list_facts_for_version(
        db,
        document_id,
        version_id,
        limit=limit,
        cursor=cursor,
        fact_type=fact_type,
        include_rejected=include_rejected,
    )
    response.headers["Cache-Control"] = "private, no-store"  # medical content: never cached
    return FactPageResponse(
        items=[fact_response(fact) for fact in page.items], next_cursor=page.next_cursor
    )


@router.get(
    "/facts/{fact_id}",
    operation_id="getFact",
    summary="One fact with all of its evidence, in whatever state it is in",
    response_model=FactResponse,
    responses=problem_responses(404),
)
def get_fact(
    fact_id: UUID, response: Response, db: Annotated[Database, Depends(get_database)]
) -> FactResponse:
    fact = fact_service.get_fact(db, fact_id)
    response.headers["Cache-Control"] = "private, no-store"
    return fact_response(fact)
