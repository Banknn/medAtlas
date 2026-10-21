"""The `normalize` stage: a two-phase stage that maps the wordings of a version's facts to concepts.

Prepare (no transaction open) reads the version's facts in short transactions, runs the pipeline,
and keeps the validated candidates in memory. Commit (inside the worker's transaction) stores them
as `unverified` mappings and the worker marks the run `succeeded` in that same transaction, so a
run's mappings and its success are written together or not at all (ADR-0013 amendment). The model
is never called inside a transaction (ADR-0014); `generate` enforces it.

Only a wording that has no mapping yet is worked on, so asking again changes nothing that exists
and never overrides a decision. A run records the component, prompt version, provider, and model
it was queued for. This stage does the work only if it is exactly that component: a worker set up
with another model or an edited prompt fails the run with `component_unavailable` rather than do
it under the recorded label.
"""

from dataclasses import dataclass

from medatlas.ai.service import prompt_service
from medatlas.ai.type.provider import Provider
from medatlas.extraction.service.extract_stage import error_to_stage_error
from medatlas.extraction.service.normalize_pipeline import CatalogTooLargeError, run_pipeline
from medatlas.extraction.service.normalize_prompt import SUGGEST_CONCEPTS_V1
from medatlas.extraction.service.pipeline import UnusableReplyError
from medatlas.extraction.type.normalization import COMPONENT_NAME, component_version
from medatlas.fact.service import fact_service
from medatlas.platform.db import Connection
from medatlas.processing.type.run import (
    ProcessingRun,
    Stage,
    StageContext,
    StageError,
    StageOutcome,
)
from medatlas.terminology.service import mapping_service, terminology_service
from medatlas.terminology.type.terminology import MappingToRecord


@dataclass(frozen=True)
class Prepared:
    """What the prepare phase hands to the commit phase: validated candidates, in memory."""

    mappings: tuple[MappingToRecord, ...]
    rejected: int


def make_stage(provider: Provider, *, model: str) -> Stage[Prepared]:
    """The stage a worker runs for `normalize`, using this provider and model."""

    def prepare(run: ProcessingRun, context: StageContext) -> Prepared:
        # The run was queued for this code, this model, the terminology loaded then, and the
        # wordings the facts had. If a system has been loaded since, or a fact was corrected, it
        # is not done under the old label: it is asked for again.
        if (run.component_name, run.component_version, run.provider, run.model) != (
            COMPONENT_NAME,
            component_version(
                terminology_service.fingerprint(context.db),
                fact_service.mappable_fingerprint(context.db, run.document_version_id),
            ),
            provider.name,
            model,
        ):
            raise StageError("component_unavailable", retryable=False)
        stored_prompt = prompt_service.register_prompt(context.db, SUGGEST_CONCEPTS_V1)
        if stored_prompt.id != run.prompt_version_id:
            raise StageError("component_unavailable", retryable=False)

        context.heartbeat()
        wordings = fact_service.list_mappable_texts(context.db, run.document_version_id)
        done = mapping_service.mapped_keys(context.db, [w.fact_id for w in wordings])
        todo = [w for w in wordings if (w.fact_id, w.revision_number, w.field) not in done]
        try:
            result = run_pipeline(
                context.db,
                provider,
                items=todo,
                run_id=run.id,
                before_call=context.heartbeat,
            )
        except CatalogTooLargeError as error:
            raise StageError("limit_exceeded", retryable=False) from error
        except UnusableReplyError as failure:
            raise error_to_stage_error(failure) from failure
        return Prepared(mappings=result.mappings, rejected=result.rejected)

    def commit(conn: Connection, run: ProcessingRun, prepared: Prepared) -> StageOutcome:
        recorded = mapping_service.record_mappings(conn, run_id=run.id, mappings=prepared.mappings)
        return StageOutcome(
            proposals_accepted=len(prepared.mappings),
            proposals_corroborated=recorded.already_mapped,
            proposals_rejected=prepared.rejected,
        )

    return Stage(prepare=prepare, commit=commit)
