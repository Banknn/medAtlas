"""Similarity and order of a semantic scan (ADR-0025 D6, accepted as design intent 2026-11-02).

The database returns each embedded passage in scope with its vector and the keys that break ties, in
no order. Here each vector is checked and compared to the phrase's vector, and the passages are
ordered: **rounded similarity, descending, then the keys of ADR-0024 D5 as amended, ascending**
(`d.created_at`, `v.version_number`, `s.ordinal`, `c.start_offset`, `v.content_hash`, `c.id`).

*Similarity* is the cosine, computed in plain Python with `math.fsum` and `math.sqrt` (SD-2) and
rounded with `round(similarity, 6)` (P-09: accepted 2026-11-02, with the method of CD-2). There is
no threshold: every passage has a similarity. The rounding gives `-0.0` for a tiny negative cosine;
that is what `round` returns, it equals `0.0` in the order, and it is not altered.

*Failure.* A stored vector that fails the length or the norm check fails the whole scan
(`StoredVectorError`): it is never skipped and a partial answer is never returned as complete. The
norm check is P-14, applied when a vector is read as when it is written. The vectors are checked
before they are compared, so the formula above sees only vectors whose norm is in the band.

Only the keys and the similarity of each passage are kept, never its vector, so the memory of a scan
is the batch being read plus one small tuple per passage. The order does not depend on how the rows
were split into batches (`SCAN_BATCH_SIZE` is P-16).
"""

import math
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Literal
from uuid import UUID

from medatlas.ai.service.embedding_check import norm_in_band
from medatlas.search.type.embedding import SIMILARITY_DECIMALS
from medatlas.search.type.semantic import RankedPassage, ScanRow


class StoredVectorError(Exception):
    """A stored vector cannot be compared to the phrase's: its length or its norm is wrong.

    The message names the passage and the check, never a value of the vector.
    """

    def __init__(self, chunk_id: UUID, check: Literal["dimension", "norm"]) -> None:
        super().__init__(f"a stored vector failed the {check} check (chunk {chunk_id})")
        self.chunk_id = chunk_id
        self.check = check


def _norm(vector: Sequence[float]) -> float:
    return math.sqrt(math.fsum(element * element for element in vector))


def cosine(query: Sequence[float], query_norm: float, vector: Sequence[float]) -> float:
    """The cosine of two vectors of the same length whose norms are in the band."""
    dot = math.fsum(a * b for a, b in zip(query, vector, strict=True))
    return dot / (query_norm * _norm(vector))


def rank(query: Sequence[float], batches: Iterable[Sequence[ScanRow]]) -> list[RankedPassage]:
    """Every scanned passage, with its similarity to `query`, in the order of D6.

    `query` is the vector of the phrase after the reply checks, so its norm is in the band (a
    `ValueError` otherwise: that is a mistake of the caller, not of the data).
    """
    if not norm_in_band(query):
        raise ValueError("the query vector is outside the norm band")
    query_norm = _norm(query)
    scored: list[tuple[float, datetime, int, int, int, str, UUID, float]] = []
    for batch in batches:
        for row in batch:
            if len(row.vector) != len(query):
                raise StoredVectorError(row.chunk_id, "dimension")
            if not norm_in_band(row.vector):
                raise StoredVectorError(row.chunk_id, "norm")
            similarity = round(cosine(query, query_norm, row.vector), SIMILARITY_DECIMALS)
            scored.append(
                (
                    -similarity,
                    row.created_at,
                    row.version_number,
                    row.segment_ordinal,
                    row.start_offset,
                    row.content_hash,
                    row.chunk_id,
                    similarity,
                )
            )
    scored.sort()
    return [
        RankedPassage(chunk_id=entry[6], similarity=entry[7], keys=entry[1:7]) for entry in scored
    ]
