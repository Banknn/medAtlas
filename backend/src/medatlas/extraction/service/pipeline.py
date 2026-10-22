"""The extraction pipeline from a parse to validated proposals (AI-ARCHITECTURE 5.1).

    select input -> render prompt -> call model -> parse -> schema -> evidence and domain checks

It stops short of storing anything. Storing is the commit phase of the stage, which runs in the
transaction that also marks the run `succeeded`; this part may take minutes and runs with no
transaction open. The evaluation harness runs this same function over its golden documents, so
what is measured is what runs.

All or nothing for a run: if any group of segments gets no usable reply, the whole run fails, so an
incomplete extraction is never mistaken for "no conditions found". One call reads one group and
returns conditions, observations, medication statements, procedures, and events together (one run,
one prompt version).
"""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from medatlas.ai.service import structured_output
from medatlas.ai.type.invocation import Invocation, InvocationOutcome, StructuredResult
from medatlas.ai.type.provider import Provider
from medatlas.document.type.segment import Segment
from medatlas.extraction.service.prompt import EXTRACT_FACTS_V2
from medatlas.extraction.service.selector import select_groups
from medatlas.extraction.service.validation import ProposalValidator, Seen
from medatlas.extraction.type.extraction import FactExtraction
from medatlas.extraction.type.temporal import Anchor
from medatlas.fact.type.fact import (
    ConditionToRecord,
    EventToRecord,
    FactToRecord,
    MedicationToRecord,
    ObservationToRecord,
    ProcedureToRecord,
)
from medatlas.platform.db import Database


@dataclass(frozen=True)
class PipelineResult:
    """Everything that survived validation, and how much did not."""

    facts: tuple[FactToRecord, ...]  # in the order extracted: per group, by kind, conditions first
    proposals: int
    rejected: int
    rejection_counts: Mapping[str, int]  # reason code -> how many proposals, never their words
    invocations: tuple[Invocation, ...]

    @property
    def conditions(self) -> tuple[ConditionToRecord, ...]:
        return tuple(f for f in self.facts if isinstance(f, ConditionToRecord))

    @property
    def observations(self) -> tuple[ObservationToRecord, ...]:
        return tuple(f for f in self.facts if isinstance(f, ObservationToRecord))

    @property
    def medications(self) -> tuple[MedicationToRecord, ...]:
        return tuple(f for f in self.facts if isinstance(f, MedicationToRecord))

    @property
    def procedures(self) -> tuple[ProcedureToRecord, ...]:
        return tuple(f for f in self.facts if isinstance(f, ProcedureToRecord))

    @property
    def events(self) -> tuple[EventToRecord, ...]:
        return tuple(f for f in self.facts if isinstance(f, EventToRecord))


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
    anchor: Anchor | None = None,
    before_call: Callable[[], None] | None = None,
    max_attempts: int = structured_output.DEFAULT_MAX_ATTEMPTS,
) -> PipelineResult:
    """Extract the facts of a parse. Raises `UnusableReplyError` or `ExtractionLimitError`.

    `anchor` is the recorded document date, the only thing a relative time is resolved against.
    """
    seen: set[Seen] = set()
    facts: list[FactToRecord] = []
    invocations: list[Invocation] = []
    reasons: Counter[str] = Counter()
    proposals = 0
    rejected = 0
    for group in select_groups(segments):
        validator = ProposalValidator(subject_id, group, seen, anchor)
        result: StructuredResult[FactExtraction] = structured_output.generate(
            db,
            provider,
            EXTRACT_FACTS_V2,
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
        facts.extend(validator.accepted)
        reply = result.value
        proposals += (
            len(reply.conditions)
            + len(reply.observations)
            + len(reply.medications)
            + len(reply.procedures)
            + len(reply.events)
        )
        rejected += len(result.rejections)
        reasons.update(r.reason_code for r in result.rejections)
    return PipelineResult(
        facts=tuple(facts),
        proposals=proposals,
        rejected=rejected,
        rejection_counts=dict(sorted(reasons.items())),
        invocations=tuple(invocations),
    )
