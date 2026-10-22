"""Assembling a fact's provenance from what the other modules store (ADR-0022, D1).

The chain is fact, revisions, decisions, evidence, span, segment, document version, parse run, and
the extraction runs that found the evidence with the calls they made. Every link is read through the
owning module's service; this module stores nothing and decides nothing. It claims only what is
recorded: which calls were given a segment that a quote of the fact is in (a call's inputs are
recorded), and not which call produced the fact (that is not).
"""

from uuid import UUID

from medatlas.ai.service import invocation_service, prompt_service
from medatlas.ai.type.invocation import Invocation
from medatlas.document.service import document_service
from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import Fact
from medatlas.platform.db import Database
from medatlas.processing.service import run_service
from medatlas.processing.type.run import ProcessingRun
from medatlas.provenance.type.provenance import (
    FactProvenance,
    ProvenanceCall,
    ProvenanceDocument,
    ProvenanceParse,
    ProvenanceRun,
)
from medatlas.verification.service import verification_service


def _call(invocation: Invocation) -> ProvenanceCall:
    return ProvenanceCall(
        id=invocation.id,
        attempt=invocation.attempt,
        retry_of_invocation_id=invocation.retry_of_invocation_id,
        outcome=invocation.outcome,
        reason_codes=invocation.reason_codes,
        input_tokens=invocation.input_tokens,
        output_tokens=invocation.output_tokens,
        latency_ms=invocation.latency_ms,
        payload_state=invocation.payload_state,
        created_at=invocation.created_at,
    )


def _run(db: Database, run: ProcessingRun, fact: Fact, *, is_producer: bool) -> ProvenanceRun:
    """One run that found evidence for the fact: its parse, and the calls that saw its quotes."""
    found = [evidence for evidence in fact.evidence if evidence.processing_run_id == run.id]
    cited_segments = {evidence.segment_id for evidence in found}
    calls = invocation_service.list_for_run(db, run.id)
    parse: ProvenanceParse | None = None
    if run.parent_run_id is not None:
        parent = run_service.get_run(db, run.parent_run_id)
        parse = ProvenanceParse(
            run_id=parent.id,
            component_name=parent.component_name,
            component_version=parent.component_version,
            status=parent.status,
            finished_at=parent.finished_at,
        )
    prompt = (
        prompt_service.get_version(db, run.prompt_version_id)
        if run.prompt_version_id is not None
        else None
    )
    return ProvenanceRun(
        run_id=run.id,
        stage=run.stage,
        is_producer=is_producer,
        component_name=run.component_name,
        component_version=run.component_version,
        status=run.status,
        error_code=run.error_code,
        queued_at=run.queued_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        provider=run.provider,
        model=run.model,
        prompt_name=None if prompt is None else prompt.name,
        prompt_version=None if prompt is None else prompt.version,
        proposals_accepted=run.proposals_accepted,
        proposals_corroborated=run.proposals_corroborated,
        proposals_rejected=run.proposals_rejected,
        evidence_ids=tuple(evidence.id for evidence in found),
        parse=parse,
        calls_total=len(calls),
        calls=tuple(_call(c) for c in calls if cited_segments & set(c.input_ids)),
    )


def get_fact_provenance(db: Database, fact_id: UUID) -> FactProvenance:
    """The whole history of a fact in any state, rejected included. Raises 404 for an unknown id."""
    entry = fact_service.get_for_review(db, fact_id)
    fact = entry.fact
    context = entry.context
    version = document_service.get_version(db, context.document_id, context.version_id)
    history = verification_service.history(db, fact_id)

    producer_id = fact.producer.run_id
    other_ids = {e.processing_run_id for e in fact.evidence} - {producer_id}
    others = sorted(
        (run_service.get_run(db, run_id) for run_id in other_ids),
        key=lambda run: (run.queued_at, str(run.id)),
    )
    runs = [_run(db, run_service.get_run(db, producer_id), fact, is_producer=True)]
    runs.extend(_run(db, run, fact, is_producer=False) for run in others)

    return FactProvenance(
        entry=entry,
        document=ProvenanceDocument(
            document_id=context.document_id,
            version_id=context.version_id,
            version_number=version.version_number,
            file_name=context.file_name,
            document_type=context.document_type,
            content_hash=version.content_hash,
            ingested_at=version.ingested_at,
        ),
        history=history,
        runs=tuple(runs),
    )
