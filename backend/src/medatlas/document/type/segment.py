"""Types for parsed documents: segments, the parsers that produce them, and their response shapes.

A parser turns the stored bytes of one document version into a list of segments. Which parser ran,
and at which version, is recorded on the processing run that wrote the segments (docs/PARSING.md).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from medatlas.processing.type.run import ProcessingRun, ProcessingRunResponse

SegmentKind = Literal["section", "paragraph"]


class SourceTextError(Exception):
    """The stored bytes are not text a parser can read."""


class SegmentLimitError(Exception):
    """The document would produce more segments than a parse is allowed to write."""


@dataclass(frozen=True)
class ParsedSegment:
    """A segment as a parser produced it, before it is stored.

    `ordinal` is the 1-based position in reading order. A parent always comes before its children,
    and `parent_ordinal` names it (None for a top-level segment).
    """

    kind: SegmentKind
    ordinal: int
    path: str
    parent_ordinal: int | None
    text: str


@dataclass(frozen=True)
class Parser:
    """A deterministic parser: the same bytes always give the same segments.

    `name` and `version` are recorded on every run that uses it. Changing what a parser produces
    means a new version, never an edit to an old one's behaviour.
    """

    name: str
    version: str
    parse: Callable[[bytes], list[ParsedSegment]]


@dataclass(frozen=True)
class Segment:
    """One stored, immutable piece of a parsed document version."""

    id: UUID
    document_version_id: UUID
    parse_run_id: UUID
    kind: SegmentKind
    ordinal: int
    path: str
    parent_id: UUID | None
    text: str


@dataclass(frozen=True)
class SegmentPage:
    run: ProcessingRun
    items: list[Segment]
    next_cursor: str | None


class SegmentResponse(BaseModel):
    """A segment as the API shows it. Its text is document content, as sensitive as the document."""

    id: UUID
    kind: SegmentKind
    ordinal: int
    path: str
    parent_id: UUID | None
    text: str


class SegmentPageResponse(BaseModel):
    """One page of the segments of one parse, with the run that produced them."""

    parse_run: ProcessingRunResponse
    items: list[SegmentResponse]
    next_cursor: str | None
