"""Checking each proposal of a model's reply, one by one (AI-ARCHITECTURE 5.2 and 6.2).

By the time a reply gets here it has been parsed and has passed the schema. What it says is still
untrusted. Each proposal is judged on its own, so one bad proposal does not discard the good ones
(ADR-0003), and the first check a proposal fails is its reason:

* evidence layer: the segment it names was one the model was given (a closed world, so a made-up
  label is a fabricated citation); and its quote occurs in that segment, exactly once. An
  observation's, a medication statement's, a procedure's, or an event's **time** is judged the
  same way, with its own reasons
  (`time_unknown_segment`, `time_quote_not_found`, `time_quote_ambiguous`): a time the model
  claims but the note does not contain rejects the whole proposal, because the note is not claimed
  to state no time when the model said it did (ADR-0017);
* domain layer: each text the proposal states (a condition, a name, a value, a unit, a dose, a
  procedure, an event, ...) is not empty or oversized and appears in its own quote, a status comes
  with the words that state
  it, the time's expression appears in its own quote, and the proposal is not a repeat of one
  already accepted in this run.

Nothing is computed, converted, or completed here: a value, a unit, a dose, a range, and a flag are
the note's own words. The one derived value is the numeric parse of a plain decimal, which the
database holds to exactly that. A time expression is resolved by `temporal_resolver`, which has no
default and no clock.

Reasons are codes, never the proposal's words. The span of an accepted proposal is a range of the
**source** text found here by deterministic code: the model never supplies an offset.
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from medatlas.ai.service.closed_world import find_unknown_ids
from medatlas.ai.type.invocation import ProposalRejection
from medatlas.document.type.segment import Segment
from medatlas.extraction.service.quote_locator import Located, locate_quote
from medatlas.extraction.service.selector import InputGroup
from medatlas.extraction.service.temporal_resolver import resolve
from medatlas.extraction.type.extraction import (
    ConditionProposal,
    EventProposal,
    FactExtraction,
    MedicationProposal,
    ObservationProposal,
    ProcedureProposal,
    TimeProposal,
)
from medatlas.extraction.type.temporal import RESOLVER_VERSION, Anchor
from medatlas.fact.service.proposal_key import fact_key, normalise
from medatlas.fact.type.fact import (
    ConditionToRecord,
    EventToRecord,
    FactToRecord,
    LocatedSpan,
    MedicationToRecord,
    ObservationToRecord,
    ProcedureToRecord,
    TemporalToRecord,
)

CONDITION_MAX_CHARS = 500
PROCEDURE_MAX_CHARS = 500
EVENT_MAX_CHARS = 500
NAME_MAX_CHARS = 200
VALUE_MAX_CHARS = 100
UNIT_MAX_CHARS = 50
RANGE_MAX_CHARS = 100
FLAG_MAX_CHARS = 50
SUBSTANCE_MAX_CHARS = 200
DOSE_MAX_CHARS = 100
ROUTE_MAX_CHARS = 50
FREQUENCY_MAX_CHARS = 100
STATUS_WORDS_MAX_CHARS = 100
TIME_EXPRESSION_MAX_CHARS = 200

# A plain decimal: the only value text that has a numeric. The database holds a numeric to exactly
# this parse (migration 0014), so the two must agree.
_PLAIN_DECIMAL = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?", re.ASCII)

_Proposal = (
    ConditionProposal | ObservationProposal | MedicationProposal | ProcedureProposal | EventProposal
)

# A proposal already accepted in this run: its key, and the place (segment and range) it points at.
Seen = tuple[str, UUID, int, int]
Rejection = tuple[str, str]  # (layer, reason code)


@dataclass(frozen=True)
class _Found:
    """A quote located in one segment of the group."""

    segment: Segment
    located: Located
    text: str  # the source's own words at that range


def clean(text: str | None) -> str | None:
    """Runs of whitespace collapsed; a blank is the same as nothing."""
    cleaned = " ".join(text.split()) if text else ""
    return cleaned or None


def in_quote(needle: str, quote: str) -> bool:
    """Do these words appear in the quote (letter case and whitespace aside)?"""
    return normalise(needle) in normalise(quote)


def token_in_quote(needle: str, quote: str) -> bool:
    """Do these words appear as a whole token: `1` is not found in `118`, nor `g/L` in `mg/L`.

    A boundary is required only at an edge that is a letter or a digit, so `%` and `<5` are found
    next to a number. A digit is also not found as part of a longer decimal (`2` in `11.2`).
    """
    wanted, haystack = normalise(needle), normalise(quote)
    if not wanted:
        return False
    before = r"(?<!\w)(?<!\d[.,])" if wanted[0].isalnum() else ""
    after = r"(?!\w)(?![.,]\d)" if wanted[-1].isalnum() else ""
    return re.search(before + re.escape(wanted) + after, haystack) is not None


class ProposalValidator:
    """Judges the proposals of one reply. `seen` is shared by the replies of one run.

    A repeat of the same wording (and, for every kind but a condition, the same time) at another
    place is not a duplicate: it is the same fact found again, and its place is recorded as more
    evidence. Only the same proposal at the same place, listed twice, is rejected. `anchor` is the
    recorded document date, or None: with none, a relative time is unresolved.

    Rejection indexes count the conditions first, then the observations, the medications, the
    procedures, and the events (the kinds M5 and M6 had keep the indexes they had).
    """

    def __init__(
        self, subject_id: UUID, group: InputGroup, seen: set[Seen], anchor: Anchor | None = None
    ) -> None:
        self._subject_id = subject_id
        self._group = group
        self._seen = seen
        self._anchor = anchor
        self.accepted: list[FactToRecord] = []

    def check(self, reply: FactExtraction) -> list[ProposalRejection]:
        """Reject what cannot be trusted; keep the rest in `accepted`, in the order given."""
        self.accepted = []
        rejections: list[ProposalRejection] = []
        proposals: list[_Proposal] = [
            *reply.conditions,
            *reply.observations,
            *reply.medications,
            *reply.procedures,
            *reply.events,
        ]
        for index, proposal in enumerate(proposals):
            verdict = self._judge(proposal)
            if isinstance(verdict, tuple):
                rejections.append(
                    ProposalRejection(index, verdict[0], verdict[1])  # type: ignore[arg-type]
                )
            else:
                self.accepted.append(verdict)
        return rejections

    # --- one proposal -----------------------------------------------------------------------

    def _judge(self, proposal: "_Proposal") -> FactToRecord | Rejection:
        found = self._locate(proposal.segment, proposal.quote)
        if isinstance(found, tuple):
            return found
        built: FactToRecord | Rejection
        if isinstance(proposal, ConditionProposal):
            built = self._condition(proposal, found)
        elif isinstance(proposal, ObservationProposal):
            built = self._observation(proposal, found)
        elif isinstance(proposal, MedicationProposal):
            built = self._medication(proposal, found)
        elif isinstance(proposal, ProcedureProposal):
            built = self._procedure(proposal, found)
        else:
            built = self._event(proposal, found)
        if isinstance(built, tuple):
            return built
        key = fact_key(self._subject_id, found.segment.document_version_id, built)
        mark = (key, found.segment.id, found.located.start, found.located.end)
        if mark in self._seen:
            return ("domain", "duplicate_proposal")
        self._seen.add(mark)
        return built

    def _locate(self, label: str, quote: str, prefix: str = "") -> _Found | Rejection:
        """The segment and exact place of a quote, or why it cannot be trusted."""
        labels = self._group.labels
        if find_unknown_ids([label], labels):
            return ("evidence", f"{prefix}unknown_segment")
        segment = labels[label]
        located = locate_quote(quote, segment.text)
        if not isinstance(located, Located):
            reason = "quote_not_found" if located == "not_found" else "quote_ambiguous"
            return ("evidence", f"{prefix}{reason}")
        return _Found(segment, located, segment.text[located.start : located.end])

    @staticmethod
    def _span(found: _Found) -> LocatedSpan:
        return LocatedSpan(found.segment.id, found.located.start, found.located.end, found.text)

    # --- conditions (unchanged from M5a) ----------------------------------------------------

    def _condition(
        self, proposal: ConditionProposal, found: _Found
    ) -> ConditionToRecord | Rejection:
        condition = " ".join(proposal.condition.split())
        if not condition:
            return ("domain", "empty_condition")
        if len(condition) > CONDITION_MAX_CHARS:
            return ("domain", "condition_too_long")
        if not in_quote(condition, found.text):
            return ("domain", "value_not_in_quote")
        return ConditionToRecord(
            condition_text=condition,
            polarity=proposal.polarity,
            experiencer=proposal.experiencer,
            modality=proposal.modality,
            certainty=proposal.certainty,
            span=self._span(found),
        )

    # --- observations -----------------------------------------------------------------------

    def _observation(
        self, proposal: ObservationProposal, found: _Found
    ) -> ObservationToRecord | Rejection:
        name = clean(proposal.name)
        if name is None:
            return ("domain", "empty_name")
        if len(name) > NAME_MAX_CHARS:
            return ("domain", "name_too_long")
        if not in_quote(name, found.text):
            return ("domain", "name_not_in_quote")

        value = clean(proposal.value)
        if value is None:
            return ("domain", "empty_value")
        if len(value) > VALUE_MAX_CHARS:
            return ("domain", "value_too_long")
        if not token_in_quote(value, found.text):
            return ("domain", "value_not_in_quote")

        unit = clean(proposal.unit)
        if unit is not None:
            if len(unit) > UNIT_MAX_CHARS:
                return ("domain", "unit_too_long")
            if not token_in_quote(unit, found.text):
                return ("domain", "unit_not_in_quote")
        reference_range = clean(proposal.reference_range)
        if reference_range is not None:
            if len(reference_range) > RANGE_MAX_CHARS:
                return ("domain", "range_too_long")
            if not in_quote(reference_range, found.text):
                return ("domain", "range_not_in_quote")
        flag = clean(proposal.flag)
        if flag is not None:
            if len(flag) > FLAG_MAX_CHARS:
                return ("domain", "flag_too_long")
            if not token_in_quote(flag, found.text):
                return ("domain", "flag_not_in_quote")

        temporal = self._time(proposal.time)
        if isinstance(temporal, tuple):
            return temporal
        return ObservationToRecord(
            name=name,
            value_text=value,
            value_numeric=Decimal(value) if _PLAIN_DECIMAL.fullmatch(value) else None,
            unit=unit,
            reference_range=reference_range,
            flag=flag,
            polarity=proposal.polarity,
            experiencer=proposal.experiencer,
            modality=proposal.modality,
            certainty=proposal.certainty,
            span=self._span(found),
            temporal=temporal,
        )

    # --- medication statements --------------------------------------------------------------

    def _medication(
        self, proposal: MedicationProposal, found: _Found
    ) -> MedicationToRecord | Rejection:
        substance = clean(proposal.substance)
        if substance is None:
            return ("domain", "empty_substance")
        if len(substance) > SUBSTANCE_MAX_CHARS:
            return ("domain", "substance_too_long")
        if not in_quote(substance, found.text):
            return ("domain", "substance_not_in_quote")

        dose = clean(proposal.dose)
        if dose is not None:
            if len(dose) > DOSE_MAX_CHARS:
                return ("domain", "dose_too_long")
            if not token_in_quote(dose, found.text):
                return ("domain", "dose_not_in_quote")
        route = clean(proposal.route)
        if route is not None:
            if len(route) > ROUTE_MAX_CHARS:
                return ("domain", "route_too_long")
            if not in_quote(route, found.text):
                return ("domain", "route_not_in_quote")
        frequency = clean(proposal.frequency)
        if frequency is not None:
            if len(frequency) > FREQUENCY_MAX_CHARS:
                return ("domain", "frequency_too_long")
            if not in_quote(frequency, found.text):
                return ("domain", "frequency_not_in_quote")

        # A status is stored only with the words that state it: a status the quote does not say is
        # never accepted, so it cannot be inferred from a heading or from context.
        status_words = clean(proposal.status_words)
        if (proposal.status is None) != (status_words is None):
            return ("domain", "status_incomplete")
        if status_words is not None:
            if len(status_words) > STATUS_WORDS_MAX_CHARS:
                return ("domain", "status_words_too_long")
            if not token_in_quote(status_words, found.text):
                return ("domain", "status_not_in_quote")

        temporal = self._time(proposal.time)
        if isinstance(temporal, tuple):
            return temporal
        return MedicationToRecord(
            substance=substance,
            dose=dose,
            route=route,
            frequency=frequency,
            status=proposal.status,
            status_text=status_words,
            polarity=proposal.polarity,
            experiencer=proposal.experiencer,
            modality=proposal.modality,
            certainty=proposal.certainty,
            span=self._span(found),
            temporal=temporal,
        )

    # --- procedures and events --------------------------------------------------------------

    def _procedure(
        self, proposal: ProcedureProposal, found: _Found
    ) -> ProcedureToRecord | Rejection:
        procedure = clean(proposal.procedure)
        if procedure is None:
            return ("domain", "empty_procedure")
        if len(procedure) > PROCEDURE_MAX_CHARS:
            return ("domain", "procedure_too_long")
        if not in_quote(procedure, found.text):
            return ("domain", "procedure_not_in_quote")
        temporal = self._time(proposal.time)
        if isinstance(temporal, tuple):
            return temporal
        return ProcedureToRecord(
            procedure_text=procedure,
            polarity=proposal.polarity,
            experiencer=proposal.experiencer,
            modality=proposal.modality,
            certainty=proposal.certainty,
            span=self._span(found),
            temporal=temporal,
        )

    def _event(self, proposal: EventProposal, found: _Found) -> EventToRecord | Rejection:
        event = clean(proposal.event)
        if event is None:
            return ("domain", "empty_event")
        if len(event) > EVENT_MAX_CHARS:
            return ("domain", "event_too_long")
        if not in_quote(event, found.text):
            return ("domain", "event_not_in_quote")
        temporal = self._time(proposal.time)
        if isinstance(temporal, tuple):
            return temporal
        return EventToRecord(
            event_text=event,
            polarity=proposal.polarity,
            experiencer=proposal.experiencer,
            modality=proposal.modality,
            certainty=proposal.certainty,
            span=self._span(found),
            temporal=temporal,
        )

    # --- time -------------------------------------------------------------------------------

    def _time(self, proposed: TimeProposal | None) -> TemporalToRecord | Rejection:
        """The time of a proposal: none stated, or located, checked, and resolved by code."""
        if proposed is None:
            return TemporalToRecord(
                basis="not_stated",
                certainty="unknown",
                phrase=None,
                phrase_span=None,
                start=None,
                end=None,
                precision=None,
                anchor_start=None,
                anchor_precision=None,
                resolver_version=RESOLVER_VERSION,
            )
        found = self._locate(proposed.segment, proposed.quote, "time_")
        if isinstance(found, tuple):
            return found
        expression = clean(proposed.expression)
        if expression is None:
            return ("domain", "empty_time_expression")
        if len(expression) > TIME_EXPRESSION_MAX_CHARS:
            return ("domain", "time_expression_too_long")
        if not in_quote(expression, found.text):
            return ("domain", "time_expression_not_in_quote")

        resolution = resolve(expression, self._anchor)
        # Code never records a time as more certain than its own words ("about two weeks ago").
        hedged = resolution.hedged and proposed.certainty == "stated"
        return TemporalToRecord(
            basis=resolution.basis,
            certainty="hedged" if hedged else proposed.certainty,
            phrase=expression,
            phrase_span=self._span(found),
            start=resolution.start,
            end=resolution.end,
            precision=resolution.precision,
            anchor_start=resolution.anchor.start if resolution.anchor else None,
            anchor_precision=resolution.anchor.precision if resolution.anchor else None,
            resolver_version=RESOLVER_VERSION,
        )
