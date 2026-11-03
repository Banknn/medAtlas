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
# How a passage was found. A fact hit is always `keyword` (ADR-0025 A-4 = A: the shared `Method`
# and `FactHitResponse.method` do not change). `hybrid` joins this type with the hybrid mode (S5).
PassageMethod = Literal["keyword", "semantic"]
# What a search is asked to do (ADR-0025 P-12a). A passage hit of `keyword` or `semantic` mode says
# so in `PassageHitResponse.method`; a hit of `hybrid` mode says `hybrid` in its own types below.
SearchMode = Literal["keyword", "semantic", "hybrid"]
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
    """A piece of a document's own text that was found by words (`keyword`) or by a likeness of
    character patterns (`semantic`).

    `text` is exactly the segment's text at `start_offset` to `end_offset`; `highlights` are
    ranges of `text`, in characters, never markup. For a `semantic` hit `score` is a similarity
    (a cosine, rounded to 6 decimals): not a probability, a clinical measurement, or evidence of
    relevance. A `semantic` hit marks no words and lists no matched terms, because it was not
    found by any.
    """

    chunk_id: UUID
    method: PassageMethod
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


class ContributionResponse(BaseModel):
    """One method's part in placing a hybrid hit (ADR-0025 D7, S5 decision D-04).

    `rank` is the 1-based position of the passage in that method's own result order, and `score` is
    that method's own score for it: `ts_rank_cd` for `keyword`, the similarity for `semantic`. It is
    not a term of the fusion.
    """

    method: Literal["keyword", "semantic"]
    rank: int
    score: float


class HybridSemanticOnlyPassageHitResponse(BaseModel):
    """A passage of a hybrid answer that only the semantic method placed.

    `score` is the fused score: the exact sum of `1 / (60 + rank)` over the methods that placed the
    passage, converted to the nearest double with no rounding; equal scores are exact ties, and the
    order is by the exact fraction (S5 decision D-02). `contributions` lists the methods that placed
    it, keyword first. A passage that no keyword match placed has **no** `highlights` and **no**
    `matched_terms` (S5 decision D-08): the fields are not part of this type.
    """

    chunk_id: UUID
    method: Literal["hybrid"]
    score: float
    text: str
    segment_id: UUID
    segment_path: str
    segment_ordinal: int
    start_offset: int
    end_offset: int
    document: SearchDocumentResponse
    contributions: list[ContributionResponse]


class HybridPassageHitResponse(HybridSemanticOnlyPassageHitResponse):
    """A passage of a hybrid answer that the keyword method placed (and the semantic method may
    have placed as well): the same fields, and the words that matched, as ranges of `text`."""

    highlights: list[HighlightResponse]
    matched_terms: list[str]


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


class EmbeddedCoverageResponse(BaseModel):
    """How many of the passages in scope have an embedding by the embedder, and how many do not."""

    embedded: int
    not_embedded: int


class EmbedderResponse(BaseModel):
    """The embedder that made the comparison."""

    provider: str
    model: str


class SemanticPassageResultsResponse(PassageResultsResponse):
    """The passages of a search by meaning (`mode=semantic`), with what a reader needs to weigh.

    `total` is the number of passages in scope that have an embedding (the same number as
    `coverage.embedded`), because there is no threshold: every one of them has a similarity.
    `test_only` is true when the embedder is a test-only one, as the only embedder of M12 is.
    """

    coverage: EmbeddedCoverageResponse
    embedder: EmbedderResponse
    test_only: bool


class HybridPassageResultsResponse(BaseModel):
    """The passages of a search by both methods (`mode=hybrid`).

    `total` is the number of distinct passages that either method placed within its depth (S5
    decision D-03); it is not the number of keyword matches, and the fusion never sees a passage
    beyond the depth of both lists. `coverage`, `embedder`, and `test_only` are as in semantic mode.
    """

    items: list[HybridPassageHitResponse | HybridSemanticOnlyPassageHitResponse]
    total: int
    truncated: bool
    coverage: EmbeddedCoverageResponse
    embedder: EmbedderResponse
    test_only: bool


class FactResultsResponse(BaseModel):
    items: list[FactHitResponse]
    total: int
    truncated: bool


class SearchResponse(BaseModel):
    """The two lists of a search. `total` is how many matched; `truncated` is true when fewer are
    listed than matched, so the reader must narrow the search."""

    subject_id: UUID
    # In keyword mode this is the plain list (the response is what M11 gave); in semantic mode it
    # also carries `coverage`, `embedder`, and `test_only`, which keyword mode does not emit; in
    # hybrid mode it carries the same three and its hits are of the hybrid types.
    passages: PassageResultsResponse | SemanticPassageResultsResponse | HybridPassageResultsResponse
    facts: FactResultsResponse
