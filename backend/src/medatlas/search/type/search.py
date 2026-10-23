"""Types for keyword search: what is asked, what is found, and the answer's shape (ADR-0024).

A search is always inside one named subject. It returns two lists that are never merged, because a
passage's score and a fact's score come from different texts and cannot be compared: **passages**
(pieces of a document's own text) and **facts** (what a model found there, with its state). Every
hit says how it was found (`keyword`), how well, and where: a passage is a place in a document
version, and a fact carries the document it came from. The words that matched are marked in the
text, so a reader can see why a hit is there.
"""

from dataclasses import dataclass
from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from medatlas.fact.type.fact import FactResponse, ReviewEntry, VerificationState
from medatlas.subject.type.partial_date import PartialDate
from medatlas.subject.type.subject import PartialDateModel

# What a search shows when the caller does not choose: everything a reviewer has not rejected (the
# default-view rule, DATA-MODEL 4.4). A rejected fact is shown only when asked for.
DEFAULT_STATES: tuple[VerificationState, ...] = ("unverified", "verified", "corrected")

DEFAULT_LIMIT = 20
MAX_LIMIT = 100
# A search phrase, not a document: long enough for a sentence, short enough that it cannot be used
# to make the database work on a pasted page.
MAX_QUERY_CHARS = 200

Method = Literal["keyword"]
# The words of a fact that a search matches (ADR-0024, D4): the typed content of its current
# revision, and nothing else. Never the evidence quote, the time phrase, or a concept mapping.
FactField = Literal[
    "condition_text",
    "name",
    "value_text",
    "unit",
    "reference_range",
    "flag",
    "substance",
    "dose",
    "route",
    "frequency",
    "status_text",
    "procedure_text",
    "event_text",
]


@dataclass(frozen=True)
class Highlight:
    """A range of a text that matched, in characters (Unicode code points) from 0, end exclusive."""

    start: int
    end: int


@dataclass(frozen=True)
class DocumentRef:
    """The document version a hit is in, so a reader can go to it."""

    document_id: UUID
    version_id: UUID
    version_number: int
    file_name: str
    document_type: str
    document_date: PartialDate | None


@dataclass(frozen=True)
class PassageHit:
    chunk_id: UUID
    score: float
    text: str
    highlights: tuple[Highlight, ...]
    matched_terms: tuple[str, ...]
    segment_id: UUID
    segment_path: str
    segment_ordinal: int
    start_offset: int
    end_offset: int
    document: DocumentRef


@dataclass(frozen=True)
class FieldMatch:
    """One word-field of a fact that matched, its text, and the words in it that did."""

    field: FactField
    text: str
    highlights: tuple[Highlight, ...]


@dataclass(frozen=True)
class FactHit:
    score: float
    entry: ReviewEntry
    matched_fields: tuple[FieldMatch, ...]
    matched_terms: tuple[str, ...]
    document: DocumentRef


@dataclass(frozen=True)
class PassageResults:
    items: list[PassageHit]
    total: int


@dataclass(frozen=True)
class FactResults:
    items: list[FactHit]
    total: int


@dataclass(frozen=True)
class SearchResults:
    passages: PassageResults
    facts: FactResults


@dataclass(frozen=True)
class SearchFilters:
    """What narrows a search. Nothing here widens it beyond the subject."""

    document_types: tuple[str, ...] | None = None
    states: tuple[VerificationState, ...] = DEFAULT_STATES
    date_from: date | None = None
    date_to: date | None = None


# --- the answer ---------------------------------------------------------------------------------


class HighlightResponse(BaseModel):
    start: int
    end: int


class SearchDocumentResponse(BaseModel):
    document_id: UUID
    version_id: UUID
    version_number: int
    file_name: str
    document_type: str
    document_date: PartialDateModel | None


class PassageHitResponse(BaseModel):
    """A piece of a document's own text that contains the words searched for.

    `text` is exactly the segment's text at `start_offset` to `end_offset`; `highlights` are
    ranges of `text`, in characters, never markup.
    """

    chunk_id: UUID
    method: Method
    score: float
    text: str
    highlights: list[HighlightResponse]
    matched_terms: list[str]
    segment_id: UUID
    segment_path: str
    segment_ordinal: int
    start_offset: int
    end_offset: int
    document: SearchDocumentResponse


class FieldMatchResponse(BaseModel):
    field: FactField
    text: str
    highlights: list[HighlightResponse]


class FactHitResponse(BaseModel):
    """A fact whose words contain the words searched for, exactly as the fact endpoints return it.

    A match says the fact's words contain the query's words. It says nothing about whether the
    fact is affirmed or absent: `fact` carries its state, certainty, and assertion attributes.
    """

    method: Method
    score: float
    fact: FactResponse
    matched_fields: list[FieldMatchResponse]
    matched_terms: list[str]
    document: SearchDocumentResponse


class PassageResultsResponse(BaseModel):
    items: list[PassageHitResponse]
    total: int
    truncated: bool


class FactResultsResponse(BaseModel):
    items: list[FactHitResponse]
    total: int
    truncated: bool


class SearchResponse(BaseModel):
    """The two lists of a search. `total` is how many matched; `truncated` is true when fewer are
    listed than matched, so the reader must narrow the search."""

    subject_id: UUID
    passages: PassageResultsResponse
    facts: FactResultsResponse
