"""Checking each proposal of a model's reply, one by one (AI-ARCHITECTURE 5.2 and 6.2).

By the time a reply gets here it has been parsed and has passed the schema. What it says is still
untrusted. Each proposal is judged on its own, so one bad proposal does not discard the good ones
(ADR-0003), and the first check a proposal fails is its reason:

* evidence layer: the segment it names was one the model was given (a closed world, so a made-up
  label is a fabricated citation); and its quote occurs in that segment, exactly once;
* domain layer: the condition is not empty or oversized, appears in its own quote, and is not a
  repeat of a proposal already accepted in this run.

Reasons are codes, never the proposal's words. The span of an accepted proposal is a range of the
**source** text found here by deterministic code: the model never supplies an offset.
"""

from uuid import UUID

from medatlas.ai.service.closed_world import find_unknown_ids
from medatlas.ai.type.invocation import ProposalRejection
from medatlas.extraction.service.quote_locator import Located, locate_quote
from medatlas.extraction.service.selector import InputGroup
from medatlas.extraction.type.extraction import ConditionExtraction, ConditionProposal
from medatlas.fact.service.proposal_key import normalise, proposal_key
from medatlas.fact.type.fact import ConditionToRecord, LocatedSpan

CONDITION_MAX_CHARS = 500

# A proposal already accepted in this run: its key, and the place (segment and range) it points at.
Seen = tuple[str, UUID, int, int]


class ProposalValidator:
    """Judges the proposals of one reply. `seen` is shared by the replies of one run.

    A repeat of the same wording at another place is not a duplicate: it is the same fact found
    again, and its place is recorded as more evidence. Only the same proposal at the same place,
    listed twice, is rejected.
    """

    def __init__(self, subject_id: UUID, group: InputGroup, seen: set[Seen]) -> None:
        self._subject_id = subject_id
        self._group = group
        self._seen = seen
        self.accepted: list[ConditionToRecord] = []

    def check(self, reply: ConditionExtraction) -> list[ProposalRejection]:
        """Reject what cannot be trusted; keep the rest in `accepted`, in the order given."""
        self.accepted = []
        rejections: list[ProposalRejection] = []
        for index, proposal in enumerate(reply.conditions):
            verdict = self._judge(proposal)
            if isinstance(verdict, ConditionToRecord):
                self.accepted.append(verdict)
            else:
                rejections.append(
                    ProposalRejection(index, verdict[0], verdict[1])  # type: ignore[arg-type]
                )
        return rejections

    def _judge(self, proposal: ConditionProposal) -> ConditionToRecord | tuple[str, str]:
        labels = self._group.labels
        if find_unknown_ids([proposal.segment], labels):
            return ("evidence", "unknown_segment")
        segment = labels[proposal.segment]
        located = locate_quote(proposal.quote, segment.text)
        if not isinstance(located, Located):
            return ("evidence", "quote_not_found" if located == "not_found" else "quote_ambiguous")

        source_quote = segment.text[located.start : located.end]
        condition = " ".join(proposal.condition.split())
        if not condition:
            return ("domain", "empty_condition")
        if len(condition) > CONDITION_MAX_CHARS:
            return ("domain", "condition_too_long")
        if normalise(condition) not in normalise(source_quote):
            return ("domain", "value_not_in_quote")

        record = ConditionToRecord(
            condition_text=condition,
            polarity=proposal.polarity,
            experiencer=proposal.experiencer,
            modality=proposal.modality,
            certainty=proposal.certainty,
            span=LocatedSpan(segment.id, located.start, located.end, source_quote),
        )
        key = proposal_key(self._subject_id, segment.document_version_id, record)
        mark = (key, segment.id, located.start, located.end)
        if mark in self._seen:
            return ("domain", "duplicate_proposal")
        self._seen.add(mark)
        return record
