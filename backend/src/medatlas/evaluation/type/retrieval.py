"""Types for the retrieval evaluation: labelled queries, and how well they were answered.

A **labelled query** is made from an answer key (ADR-0024, D6): the words the key gives a statement
are the query, and the places where the key lists a statement with those same words are the
passages that should be found. The queries are therefore the key's own words; the evaluation
measures the index and the ranking over text that the key labels by those same words. It does not
measure synonyms, abbreviations, or real notes.
"""

from dataclasses import dataclass, field
from typing import Literal

from medatlas.extraction.type.golden import Kind

# `phrase`: the words as a quoted phrase (next to each other, in order). `words`: the same words
# with no quotes (all present, in any order). A person types either.
Mode = Literal["phrase", "words"]
MODES: tuple[Mode, ...] = ("phrase", "words")
# The method that answers: keyword search (M11), search by meaning, or both fused (ADR-0025). The
# last two refuse the phrase form (it is quoted), so they are asked in the words form only.
Method = Literal["keyword", "semantic", "hybrid"]
METHODS: tuple[Method, ...] = ("keyword", "semantic", "hybrid")
CUTOFFS: tuple[int, ...] = (1, 5, 10)


@dataclass(frozen=True)
class Place:
    """A passage the key says states something: a document of the file and one of its segments."""

    document: str  # the key of the document in the golden file
    segment: str  # the segment's path


@dataclass(frozen=True)
class LabelledQuery:
    kind: Kind
    words: str
    # Where the key lists a statement with these words, anywhere in the file, and the character
    # ranges of the quotes in each segment (a passage is relevant if it overlaps one of them).
    relevant: dict[Place, tuple[tuple[int, int], ...]] = field(compare=False, hash=False)

    def text(self, mode: Mode) -> str:
        """The phrase to search for. Quote characters in the words are dropped, never escaped."""
        plain = " ".join(self.words.replace('"', " ").split())
        return f'"{plain}"' if mode == "phrase" else plain


@dataclass(frozen=True)
class QueryScore:
    query: LabelledQuery
    # The rank (from 1) of the first relevant passage, or None if none was in the cut.
    first_rank: int | None
    # For each cutoff, how many distinct places had a relevant passage in the top that many.
    found_at: dict[int, int]
    retrieved: int


@dataclass(frozen=True)
class Metrics:
    queries: int
    recall: dict[int, float]
    mrr: float
    no_hit: int  # queries for which nothing relevant was retrieved at all


@dataclass(frozen=True)
class ModeReport:
    mode: Mode
    overall: Metrics
    by_kind: dict[Kind, Metrics]
    method: Method = "keyword"


@dataclass(frozen=True)
class RetrievalReport:
    dataset: str
    version: int
    documents: int
    passages: int
    queries: int
    modes: tuple[ModeReport, ...]
    # Set when semantic or hybrid search was asked: how many passages were embedded (all of them,
    # or the run is refused) and by which model.
    embedded_passages: int | None = None
    embedder_model: str | None = None


class RetrievalEvalError(Exception):
    """The dataset and the database do not match (a document is missing). Carries no text."""
