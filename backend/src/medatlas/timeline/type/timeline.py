"""Types for the timeline: a subject's facts placed along time, and what the API returns.

The timeline is a read of facts, not a stored thing (DATA-MODEL 3.8). Each fact is either **dated**
(its time was placed by a stated date or by the recorded document date) or **undated**, and an
undated fact says why, because the reasons are different facts about the record and are never
merged (ADR-0017): the document states no time (`not_stated`), it states words that code could not
place (`unresolved`), or this kind of fact is not read for a time at all (`not_read`: a condition).
"""

from dataclasses import dataclass
from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from medatlas.fact.type.fact import (
    FactResponse,
    FactType,
    ReviewEntry,
    VerificationState,
)

Placement = Literal["dated", "undated"]
# Why an undated fact has no place on the line.
UndatedReason = Literal["not_stated", "unresolved", "not_read"]

# What a timeline shows when the caller does not choose: everything a reviewer has not rejected
# (the default-view rule, DATA-MODEL 4.4). A rejected fact is shown only when asked for.
DEFAULT_STATES: tuple[VerificationState, ...] = ("unverified", "verified", "corrected")

DEFAULT_LIMIT = 500
MAX_LIMIT = 500


@dataclass(frozen=True)
class TimelineEntry:
    """One fact with its document and where it sits on the line."""

    entry: ReviewEntry
    placement: Placement
    undated_reason: UndatedReason | None


@dataclass(frozen=True)
class Timeline:
    subject_id: UUID
    entries: list[TimelineEntry]
    total: int  # every fact that matched the filters, before the limit cut the list
    date_from: date | None
    date_to: date | None
    states: tuple[VerificationState, ...]
    fact_types: tuple[FactType, ...] | None


# --- the API's shapes ---------------------------------------------------------------------------


class TimelineDocumentResponse(BaseModel):
    """The document a fact was found in, so a reader can go to it."""

    document_id: UUID
    version_id: UUID
    file_name: str
    document_type: str


class TimelinePlacementResponse(BaseModel):
    """Where a fact sits: on the line, or off it and why.

    `undated_reason` is null exactly when `kind` is `dated`.
    """

    kind: Placement
    undated_reason: UndatedReason | None


class TimelineItemResponse(BaseModel):
    """A fact exactly as the facts endpoints return it, with its placement and its document."""

    placement: TimelinePlacementResponse
    document: TimelineDocumentResponse
    fact: FactResponse


class TimelineResponse(BaseModel):
    """A subject's facts in time order: dated facts first, then undated ones.

    `total` is how many facts matched the filters; `truncated` is true when `items` holds fewer
    (the list was cut at the limit, so narrow the filters). A date range applies to dated facts
    only; undated facts are returned whatever the range.
    """

    subject_id: UUID
    items: list[TimelineItemResponse]
    total: int
    truncated: bool
