"""Types for human verification: what a decision is, what a reviewer sends, and what is shown back.

A decision is one human action on a fact (DATA-MODEL 3.13, ADR-0018): verify it, correct it,
reject it, or reopen it. Decisions are recorded, never edited, and a fact's state is always the
result of its latest one. "Verified" means a reviewer confirmed the fact against the document; it
never means the statement is clinically true.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from medatlas.document.type.document import DocumentType
from medatlas.fact.type.fact import (
    Fact,
    FactResponse,
    ReviewReason,
    RevisionContent,
    RevisionResponse,
    RevisionView,
    VerificationState,
)

DecisionKind = Literal["verify", "correct", "reject", "reopen"]
MAX_REASON_LENGTH = 1000


class DecisionRequest(BaseModel):
    """A reviewer's decision about one fact."""

    model_config = ConfigDict(extra="forbid")

    decision: DecisionKind
    expected_decision_number: int | None = Field(
        default=None,
        ge=1,
        description=(
            "The number of the latest decision the reviewer has seen for this fact (the review "
            "item's `decision_number`), or null if it has none. A different number means someone "
            "decided meanwhile and the request is refused; the same request sent again after it "
            "succeeded is answered with the decision it made."
        ),
    )
    reason: str | None = Field(
        default=None,
        max_length=MAX_REASON_LENGTH,
        description="Why. Required for a correction and a rejection. The reviewer's own words.",
    )
    correction: RevisionContent | None = Field(
        default=None,
        description=(
            "For a correction only: the whole content the new revision should have (assertion "
            "attributes and the typed content of the fact's own kind). The evidence and the time "
            "stay as they are."
        ),
    )


# --- what the service works with ------------------------------------------------------------------


@dataclass(frozen=True)
class Decision:
    id: UUID
    fact_id: UUID
    decision_number: int
    decision: DecisionKind
    from_state: VerificationState
    to_state: VerificationState
    revision_number: int
    reviewer_id: UUID
    reviewer_label: str
    reason: str | None
    decided_at: datetime


@dataclass(frozen=True)
class DecisionOutcome:
    """What deciding did: the decision, the fact after it, and whether it was new (or a repeat)."""

    decision: Decision
    fact: Fact
    created: bool


@dataclass(frozen=True)
class FactHistory:
    decisions: list[Decision]
    revisions: list[RevisionView]


# --- the API's shapes -----------------------------------------------------------------------------


class DecisionResponse(BaseModel):
    id: UUID
    fact_id: UUID
    decision_number: int
    decision: DecisionKind
    from_state: VerificationState
    to_state: VerificationState
    revision_number: int
    reviewer_id: UUID
    reviewer_label: str
    reason: str | None
    decided_at: datetime


class DecisionResultResponse(BaseModel):
    """The decision recorded and the fact as it is now."""

    decision: DecisionResponse
    fact: FactResponse


class FactHistoryResponse(BaseModel):
    """Every decision and every revision of a fact, oldest first. Revision 1 is the original."""

    decisions: list[DecisionResponse]
    revisions: list[RevisionResponse]


class ReviewDocumentResponse(BaseModel):
    document_id: UUID
    version_id: UUID
    file_name: str
    document_type: DocumentType
    subject_label: str


class ReviewPromptResponse(BaseModel):
    """The prompt the producing run gave the model: its name and version, nothing else.

    Not the prompt's text or hash, and not the model or provider (those are on the fact's
    `producer`). A prompt name and a pipeline component can share a spelling; they are different
    things.
    """

    name: str
    version: int


class ReviewItemResponse(BaseModel):
    """A fact in the review list, with the document it is from and why it may need a closer look.

    The number of the fact's latest decision is carried here and nowhere on a fact (ADR-0018, D1):
    a fact's JSON is what ADR-0017 accepted.
    """

    fact: FactResponse
    decision_number: int | None = Field(
        description=(
            "The number of the latest decision made about this fact, or null if nobody has "
            "decided it. Send it back as `expected_decision_number` when deciding, so a fact "
            "decided meanwhile is refused instead of overwritten."
        ),
    )
    document: ReviewDocumentResponse
    prompt: ReviewPromptResponse
    reasons: list[ReviewReason]


class ReviewPageResponse(BaseModel):
    items: list[ReviewItemResponse]
    next_cursor: str | None
