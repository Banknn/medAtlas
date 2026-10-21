"""Types for deciding a mapping: verify it, reject it, or reopen it (ADR-0020).

The decision record is the one of ADR-0018 with a second kind of target: a decision is about a fact
or about a mapping, never both (migration 0016). A mapping is **not corrected** in M7: if the
concept is wrong the reviewer rejects the mapping and the wording stays as it was, unmapped. The
decision kinds therefore have no `correct`, and the database refuses one for a mapping.

"Verified" means a reviewer confirmed that the concept fits the fact's wording in the document. It
never means the statement is true or that the concept is the right clinical label.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from medatlas.fact.type.fact import FactResponse
from medatlas.terminology.type.terminology import Mapping, MappingResponse, MappingState
from medatlas.verification.type.verification import (
    MAX_REASON_LENGTH,
    ReviewDocumentResponse,
    ReviewPromptResponse,
)

MappingDecisionKind = Literal["verify", "reject", "reopen"]


class MappingDecisionRequest(BaseModel):
    """A reviewer's decision about one mapping."""

    model_config = ConfigDict(extra="forbid")

    decision: MappingDecisionKind
    expected_decision_number: int | None = Field(
        default=None,
        ge=1,
        description=(
            "The number of the latest decision the reviewer has seen for this mapping (the "
            "review item's `decision_number`), or null if it has none. A different number means "
            "someone decided meanwhile and the request is refused; the same request sent again "
            "after it succeeded is answered with the decision it made."
        ),
    )
    reason: str | None = Field(
        default=None,
        max_length=MAX_REASON_LENGTH,
        description="Why. Required for a rejection. The reviewer's own words.",
    )


# --- what the service works with ------------------------------------------------------------------


@dataclass(frozen=True)
class MappingDecision:
    id: UUID
    mapping_id: UUID
    decision_number: int
    decision: MappingDecisionKind
    from_state: MappingState
    to_state: MappingState
    reviewer_id: UUID
    reviewer_label: str
    reason: str | None
    decided_at: datetime


@dataclass(frozen=True)
class MappingDecisionOutcome:
    """What deciding did: the decision, the mapping after it, and whether it was new."""

    decision: MappingDecision
    mapping: Mapping
    created: bool


# --- the API's shapes -----------------------------------------------------------------------------


class MappingDecisionResponse(BaseModel):
    id: UUID
    mapping_id: UUID
    decision_number: int
    decision: MappingDecisionKind
    from_state: MappingState
    to_state: MappingState
    reviewer_id: UUID
    reviewer_label: str
    reason: str | None
    decided_at: datetime


class MappingDecisionResultResponse(BaseModel):
    """The decision recorded and the mapping as it is now."""

    decision: MappingDecisionResponse
    mapping: MappingResponse


class MappingHistoryResponse(BaseModel):
    """Every decision about a mapping, oldest first."""

    decisions: list[MappingDecisionResponse]


class MappingReviewItemResponse(BaseModel):
    """A mapping in the review list, with the document its fact is from.

    The number of the mapping's latest decision is carried here and nowhere on a mapping, as for
    a fact (ADR-0018, D1). `prompt` is set only for a mapping a model suggested: the name and
    version of the prompt its run gave the model, never its text.
    """

    mapping: MappingResponse
    decision_number: int | None = Field(
        description=(
            "The number of the latest decision made about this mapping, or null if nobody has "
            "decided it. Send it back as `expected_decision_number` when deciding."
        ),
    )
    document: ReviewDocumentResponse
    prompt: ReviewPromptResponse | None


class MappingReviewPageResponse(BaseModel):
    items: list[MappingReviewItemResponse]
    next_cursor: str | None


class MappingReviewDetailResponse(MappingReviewItemResponse):
    """One mapping with the fact it is about; the quoted words are in `fact.evidence`."""

    fact: FactResponse
