"""HTTP boundary for a fact's provenance: read-only, one fact.

The response carries the fact's quotes and the document's identity, so it is never cached. It
carries no model input or output, no prompt text, and no hash of either (ADR-0022, D4).
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from medatlas.fact.controller.fact_controller import fact_response
from medatlas.platform.db import Database
from medatlas.platform.deps import get_database
from medatlas.platform.errors import problem_responses
from medatlas.provenance.service import provenance_service
from medatlas.provenance.type.provenance import (
    FactProvenanceResponse,
    ProvenanceCall,
    ProvenanceCallResponse,
    ProvenanceDocumentResponse,
    ProvenanceParseResponse,
    ProvenancePromptResponse,
    ProvenanceRun,
    ProvenanceRunResponse,
)
from medatlas.verification.controller.verification_controller import history_response

router = APIRouter(tags=["provenance"], responses=problem_responses(422))


def _call_response(call: ProvenanceCall) -> ProvenanceCallResponse:
    return ProvenanceCallResponse(
        id=call.id,
        attempt=call.attempt,
        retry_of_invocation_id=call.retry_of_invocation_id,
        outcome=call.outcome,
        reason_codes=list(call.reason_codes),
        input_tokens=call.input_tokens,
        output_tokens=call.output_tokens,
        latency_ms=call.latency_ms,
        payload_state=call.payload_state,
        created_at=call.created_at,
    )


def _run_response(run: ProvenanceRun) -> ProvenanceRunResponse:
    return ProvenanceRunResponse(
        run_id=run.run_id,
        stage=run.stage,
        is_producer=run.is_producer,
        component_name=run.component_name,
        component_version=run.component_version,
        status=run.status,
        error_code=run.error_code,
        queued_at=run.queued_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        provider=run.provider,
        model=run.model,
        prompt=(
            None
            if run.prompt_name is None or run.prompt_version is None
            else ProvenancePromptResponse(name=run.prompt_name, version=run.prompt_version)
        ),
        proposals_accepted=run.proposals_accepted,
        proposals_corroborated=run.proposals_corroborated,
        proposals_rejected=run.proposals_rejected,
        evidence_ids=list(run.evidence_ids),
        parse=(
            None
            if run.parse is None
            else ProvenanceParseResponse(
                run_id=run.parse.run_id,
                component_name=run.parse.component_name,
                component_version=run.parse.component_version,
                status=run.parse.status,
                finished_at=run.parse.finished_at,
            )
        ),
        calls_total=run.calls_total,
        calls=[_call_response(call) for call in run.calls],
    )


@router.get(
    "/facts/{fact_id}/provenance",
    operation_id="getFactProvenance",
    summary="A fact's whole history: its document, its decisions, and how it was found",
    description=(
        "The fact as the fact endpoints return it (its evidence carries the quotes, sections, and "
        "offsets, and the run that found each), the document version it was found in with its "
        "content hash, every decision and revision in order, and every extraction run that found "
        "evidence for it, the run that created it first. Each run lists its prompt (name and "
        "version only), its model, the parse it read, and the recorded model calls that were given "
        "a segment the fact cites: that says which calls could have produced the fact, not which "
        "one did. A call is a record (outcome, reason codes, tokens, latency, and whether its "
        "payload is kept, purged, or was never kept); no model input or output is ever returned. "
        "A fact in any state can be read, a rejected one included."
    ),
    response_model=FactProvenanceResponse,
    responses=problem_responses(404),
)
def get_fact_provenance(
    fact_id: UUID, response: Response, db: Annotated[Database, Depends(get_database)]
) -> FactProvenanceResponse:
    provenance = provenance_service.get_fact_provenance(db, fact_id)
    response.headers["Cache-Control"] = "private, no-store"  # document content: never cached
    document = provenance.document
    return FactProvenanceResponse(
        fact=fact_response(provenance.entry.fact),
        document=ProvenanceDocumentResponse.model_validate(
            {
                "document_id": document.document_id,
                "version_id": document.version_id,
                "version_number": document.version_number,
                "file_name": document.file_name,
                "document_type": document.document_type,  # a name stored by the database
                "content_hash": document.content_hash,
                "ingested_at": document.ingested_at,
            }
        ),
        history=history_response(provenance.history),
        runs=[_run_response(run) for run in provenance.runs],
    )
