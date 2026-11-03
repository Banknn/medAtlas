"""Types for the scan of a semantic search (ADR-0025 D5, D6).

The scan reads, for each embedded passage in scope, its vector and the keys that order it. Nothing
but `Coverage` is returned by the API: the answer's fields are built from the winners' own query.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

# The keys that break a tie between passages (ADR-0024 D5 as amended 2026-10-24; ADR-0025 D6, D7):
# `d.created_at`, `v.version_number`, `s.ordinal`, `c.start_offset`, `v.content_hash`, then
# `c.id`. The last is the passage itself, so no two passages have the same keys.
SortKey = tuple[datetime, int, int, int, str, UUID]


@dataclass(frozen=True)
class ScanRow:
    """One embedded passage in scope: its vector, and the keys of ADR-0024 D5 as amended that break
    a tie between equal similarities (`d.created_at`, `v.version_number`, `s.ordinal`,
    `c.start_offset`, `v.content_hash`, then `c.id`)."""

    chunk_id: UUID
    vector: Sequence[float]
    created_at: datetime
    version_number: int
    segment_ordinal: int
    start_offset: int
    content_hash: str


@dataclass(frozen=True)
class RankedPassage:
    """A passage, its similarity to the phrase (already rounded, P-09), and its keys."""

    chunk_id: UUID
    similarity: float
    keys: SortKey


@dataclass(frozen=True)
class Coverage:
    """The passages in scope, by whether the embedder's model has embedded them (ADR-0025 D5)."""

    embedded: int
    not_embedded: int
