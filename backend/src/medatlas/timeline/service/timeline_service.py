"""A subject's facts along time (M8, ADR-0021).

The timeline stores nothing: it reads the facts of one subject, in the order of the time each
says it happened, and says for every fact whether it has a place on the line. The ordering is one
SQL query in `fact` (`fact_repo.list_chronologically`, where its rules are written down); what
this module adds is the question every reader of a timeline asks first, **why is this fact not on
the line?**, answered from the fact's own record and never guessed.

Nothing here interprets the order. That one fact comes before another says when the documents
state each happened, not that one caused or explains the other.
"""

from collections.abc import Sequence
from datetime import date
from uuid import UUID

from medatlas.fact.service import fact_service
from medatlas.fact.type.fact import Fact, FactType, VerificationState
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.subject.service import subject_service
from medatlas.timeline.type.timeline import (
    DEFAULT_STATES,
    Placement,
    Timeline,
    TimelineEntry,
    UndatedReason,
)


def place(fact: Fact) -> tuple[Placement, UndatedReason | None]:
    """Where a fact sits, from its time as stored. The reasons for being off the line differ.

    * no time at all (a condition is never read for one): `not_read`;
    * the document states words that code could not place: `unresolved`;
    * the document states no time: `not_stated`;
    * a stated date, or a relative phrase resolved against the recorded document date: dated.
    """
    temporal = fact.temporal
    if temporal is None:
        return "undated", "not_read"
    if temporal.basis == "unresolved":
        return "undated", "unresolved"
    if temporal.basis == "not_stated":
        return "undated", "not_stated"
    if temporal.start is None and temporal.end is None:
        # The database refuses a placed time without a bound (migration 0014); fail loudly rather
        # than draw a fact at a place nobody gave it.
        raise ValueError(f"fact {fact.id} has a placed time with no date")
    return "dated", None


def get_timeline(
    db: Database,
    subject_id: UUID,
    *,
    fact_types: Sequence[FactType] | None,
    states: Sequence[VerificationState] | None,
    date_from: date | None,
    date_to: date | None,
    limit: int,
) -> Timeline:
    """The facts of a subject in time order, filtered, each with its placement.

    Raises `subject_not_found` (404) for an unknown subject and `invalid_date_range` (422) when the
    range ends before it starts. With no `states` the timeline leaves out rejected facts; a caller
    asks for them by naming `rejected`.
    """
    subject_service.get_subject(db, subject_id)
    if date_from is not None and date_to is not None and date_from > date_to:
        raise AppError(
            "invalid_date_range", "The date range ends before it starts", status_code=422
        )
    chosen = tuple(dict.fromkeys(states)) if states else DEFAULT_STATES
    types = tuple(dict.fromkeys(fact_types)) if fact_types else None
    page = fact_service.list_chronologically(
        db,
        subject_id,
        states=chosen,
        fact_types=types,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
    )
    entries = []
    for item in page.items:
        placement, reason = place(item.fact)
        entries.append(TimelineEntry(entry=item, placement=placement, undated_reason=reason))
    return Timeline(
        subject_id=subject_id,
        entries=entries,
        total=page.total,
        date_from=date_from,
        date_to=date_to,
        states=chosen,
        fact_types=types,
    )
