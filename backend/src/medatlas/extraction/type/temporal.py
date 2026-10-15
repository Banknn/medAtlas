"""Types for resolving a time expression to dates (ADR-0017, docs/EXTRACTION.md).

A time in a document is kept honestly: the words as written, how they were resolved, and what they
were resolved against. Resolution is deterministic code, never model arithmetic, and it never fills
in what the document does not say.
"""

from dataclasses import dataclass
from datetime import date
from typing import Literal

# How fine a date is: the same three values as a subject's recorded dates. This module may not
# import `subject` (docs/ARCHITECTURE.md section 3.3), so it names them itself, and a test keeps
# the two equal.
Precision = Literal["year", "month", "day"]

# How a time was obtained. `not_stated` (no time in the document) is a different fact from
# `unresolved` (a time is stated but code cannot place it); both differ from a fact that was never
# assessed for time, which has no temporal row at all.
Basis = Literal["stated_date", "relative_to_document_date", "unresolved", "not_stated"]

# The name and version recorded with every resolution. A change to what the resolver accepts or
# computes is a new version; stored rows keep the version that produced them.
RESOLVER_NAME = "temporal_resolver"
RESOLVER_VERSION = "1"


@dataclass(frozen=True)
class Anchor:
    """The document date as a person recorded it: the first day of a period and its precision."""

    start: date
    precision: Precision


@dataclass(frozen=True)
class Resolution:
    """What an expression resolved to.

    `start` and `end` are inclusive period edges, either may be absent (`since 2019` has no end),
    and `precision` says how fine they are. `unresolved` and `not_stated` have neither. `anchor` is
    set only when a relative expression was resolved against it. `hedged` is true when the words
    themselves said "about" or "around", so a caller can never record the time as more certain
    than the words.
    """

    basis: Basis
    start: date | None = None
    end: date | None = None
    precision: Precision | None = None
    anchor: Anchor | None = None
    hedged: bool = False


NOT_STATED = Resolution(basis="not_stated")
UNRESOLVED = Resolution(basis="unresolved")
