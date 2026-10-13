"""The extraction pipeline from a parse to validated proposals (AI-ARCHITECTURE 5.1).

    select input -> render prompt -> call model -> parse -> schema -> evidence and domain checks

It stops short of storing anything. Storing is the commit phase of the stage, which runs in the
transaction that also marks the run `succeeded`; this part may take minutes and runs with no
transaction open. The evaluation harness runs this same function over its golden documents, so
what is measured is what runs.

All or nothing for a run: if any group of segments gets no usable reply, the whole run fails, so an
incomplete extraction is never mistaken for "no conditions found".
"""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from medatlas.ai.service import structured_output
from medatlas.ai.type.invocation import Invocation, InvocationOutcome, StructuredResult
from medatlas.ai.type.provider import Provider
from medatlas.document.type.segment import Segment
from medatlas.extraction.service.prompt import EXTRACT_CONDITIONS_V1
from medatlas.extraction.service.selector import select_groups
from medatlas.extraction.service.validation import ProposalValidator, Seen
from medatlas.extraction.type.extraction import ConditionExtraction
from medatlas.fact.type.fact import ConditionToRecord
from medatlas.platform.db import Database


@dataclass(frozen=True)
class PipelineResult:
    """Everything that survived validation, and how much did not."""

    conditions: tuple[ConditionToRecord, ...]
    proposals: int
    rejected: int
    rejection_counts: Mapping[str, int]  # reason code -> how many proposals, never their words
    invocations: tuple[Invocation, ...]


class UnusableReplyError(Exception):
    """A group of segments got no usable reply. Carries the call's outcome and codes, not text."""

    def __init__(self, outcome: InvocationOutcome, reason_codes: tuple[str, ...]) -> None:
        super().__init__(outcome)
        self.outcome = outcome
        self.reason_codes = reason_codes


def run_pipeline(
    db: Database,
    provider: Provider,
    *,
    subject_id: UUID,
    segments: Sequence[Segment],
    run_id: UUID | None,
    before_call: Callable[[], None] | None = None,
    max_attempts: int = structured_output.DEFAULT_MAX_ATTEMPTS,
) -> PipelineResult:
    """Extract the conditions of a parse. Raises `UnusableReplyError` or `ExtractionLimitError`."""
    seen: set[Seen] = set()
    conditions: list[ConditionToRecord] = []
    invocations: list[Invocation] = []
    reasons: Counter[str] = Counter()
    proposals = 0
    rejected = 0
    for group in select_groups(segments):
        validator = ProposalValidator(subject_id, group, seen)
        result: StructuredResult[ConditionExtraction] = structured_output.generate(
            db,
            provider,
            EXTRACT_CONDITIONS_V1,
            {"note": group.note},
            input_ids=group.segment_ids,
            max_attempts=max_attempts,
            processing_run_id=run_id,
            domain_check=validator.check,
            before_call=before_call,
        )
        invocations.extend(result.invocations)
        if result.outcome not in {"ok", "domain_invalid"} or result.value is None:
            raise UnusableReplyError(result.outcome, result.final.reason_codes)
        conditions.extend(validator.accepted)
        proposals += len(result.value.conditions)
        rejected += len(result.rejections)
        reasons.update(r.reason_code for r in result.rejections)
    return PipelineResult(
        conditions=tuple(conditions),
        proposals=proposals,
        rejected=rejected,
        rejection_counts=dict(sorted(reasons.items())),
        invocations=tuple(invocations),
    )
