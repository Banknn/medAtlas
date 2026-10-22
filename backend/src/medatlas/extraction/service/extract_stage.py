"""The `extract` stage: a two-phase stage that turns a parse into unverified facts.

Prepare (no transaction open) reads the input in short transactions, runs the pipeline, and keeps
the validated proposals in memory. Commit (inside the worker's transaction) stores them and the
worker marks the run `succeeded` in that same transaction, so a run's facts and its success are
written together or not at all (ADR-0013 amendment). The model is never called inside a
transaction (ADR-0014); `generate` enforces it.

A run records the component, prompt version, provider, and model it was queued for. This stage does
the work only if it is exactly that component: a worker set up with another model or an edited
prompt fails the run with `component_unavailable` rather than do it under the recorded label.
"""

from dataclasses import dataclass
from uuid import UUID

from medatlas.ai.service import prompt_service
from medatlas.ai.type.provider import Provider
from medatlas.document.service import version_source_service
from medatlas.extraction.service.pipeline import UnusableReplyError, run_pipeline
from medatlas.extraction.service.prompt import EXTRACT_FACTS_V2
from medatlas.extraction.service.selector import ExtractionLimitError
from medatlas.extraction.type.extraction import COMPONENT_NAME, COMPONENT_VERSION
from medatlas.extraction.type.temporal import Anchor
from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import FactToRecord
from medatlas.platform.db import Connection
from medatlas.processing.type.run import (
    ProcessingRun,
    Stage,
    StageContext,
    StageError,
    StageOutcome,
)


@dataclass(frozen=True)
class Prepared:
    """What the prepare phase hands to the commit phase: validated proposals, in memory."""

    subject_id: UUID
    facts: tuple[FactToRecord, ...]
    rejected: int


def error_to_stage_error(failure: UnusableReplyError) -> StageError:
    """Map how a call ended to the run's error code, and whether trying again could help.

    The code is the whole stored error (ADR-0013): nothing the model or the document said is in it.
    """
    codes = set(failure.reason_codes)
    if failure.outcome == "provider_error":
        if "no_recorded_response" in codes:
            return StageError("no_recorded_response", retryable=False)
        refused_for_good = bool(codes & {"unauthorized", "rejected_request"})
        return StageError("provider_unavailable", retryable=not refused_for_good)
    if failure.outcome == "refused":
        return StageError("model_refused", retryable=False)
    return StageError("model_output_invalid", retryable=True)


def make_stage(provider: Provider, *, model: str) -> Stage[Prepared]:
    """The stage a worker runs for `extract`, using this provider and model."""

    def prepare(run: ProcessingRun, context: StageContext) -> Prepared:
        if (run.component_name, run.component_version, run.provider, run.model) != (
            COMPONENT_NAME,
            COMPONENT_VERSION,
            provider.name,
            model,
        ):
            raise StageError("component_unavailable", retryable=False)
        stored_prompt = prompt_service.register_prompt(context.db, EXTRACT_FACTS_V2)
        if stored_prompt.id != run.prompt_version_id or run.parent_run_id is None:
            raise StageError("component_unavailable", retryable=False)

        context.heartbeat()
        source = version_source_service.get_version_source(context.db, run.document_version_id)
        if source.subject_id is None:  # extraction is refused for an unassigned document (ADR-0005)
            raise StageError("source_unavailable", retryable=False)
        segments = version_source_service.read_parse_segments(context.db, run.parent_run_id)
        # The recorded document date is the only anchor for a relative time. With none, a relative
        # time stays unresolved: nothing defaults to the upload time or to today.
        recorded = source.document_date
        anchor = Anchor(start=recorded.start, precision=recorded.precision) if recorded else None

        try:
            result = run_pipeline(
                context.db,
                provider,
                subject_id=source.subject_id,
                segments=segments,
                run_id=run.id,
                anchor=anchor,
                before_call=context.heartbeat,
            )
        except ExtractionLimitError as error:
            raise StageError("limit_exceeded", retryable=False) from error
        except UnusableReplyError as failure:
            raise error_to_stage_error(failure) from failure
        return Prepared(subject_id=source.subject_id, facts=result.facts, rejected=result.rejected)

    def commit(conn: Connection, run: ProcessingRun, prepared: Prepared) -> StageOutcome:
        # The model call took a while; the document may have been reassigned meanwhile (allowed
        # while it has no facts). Facts must never be attributed to the subject it had before, so
        # the subject is read again under the document lock and the run is tried again if it moved.
        current_subject = version_source_service.lock_version_subject(conn, run.document_version_id)
        if current_subject != prepared.subject_id:
            raise StageError("source_unavailable", retryable=True)
        recorded = fact_service.record_extracted_facts(
            conn,
            subject_id=prepared.subject_id,
            document_version_id=run.document_version_id,
            run_id=run.id,
            facts=prepared.facts,
        )
        return StageOutcome(
            proposals_accepted=len(prepared.facts),
            proposals_corroborated=recorded.corroborated,
            proposals_rejected=prepared.rejected,
        )

    return Stage(prepare=prepare, commit=commit)
