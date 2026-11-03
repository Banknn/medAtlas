"""Types and constants of hybrid retrieval (ADR-0025 D6, D7, D9; the S5 decisions D-01 to D-08).

Hybrid retrieval fuses two ordered lists of passages, the keyword method's and the semantic
method's, by reciprocal rank fusion. A method's list is in the order that method gives (its own
score, then the keys of ADR-0024 D5 as amended), and a passage's rank is its 1-based position in it.
"""

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal
from uuid import UUID

from medatlas.search.type.search import FactResults, PassageHit
from medatlas.search.type.semantic import Coverage, SortKey

# P-10, accepted 2026-11-02 (D-01) as an implementation parameter, not an API parameter. It is
# frozen (also for the S6 evaluation): changing it needs a dated ADR amendment. 60 is a convention,
# and no measurement chose it.
RRF_CONSTANT = 60

# P-11, accepted 2026-11-02 (D-01) as an implementation parameter, not an API parameter, and frozen
# like P-10. Each method contributes at most this many passages to a fusion; a passage beyond this
# rank in every list is never fused (ADR-0025 D6, *Depth*). It equals the largest `limit` a request
# may ask for (`MAX_LIMIT`), and a test keeps it at least that large.
FUSION_DEPTH = 100

FusionMethod = Literal["keyword", "semantic"]


@dataclass(frozen=True)
class Placed:
    """A passage as one method ordered it: that method's own score for it, and its keys.

    For the keyword method the score is `ts_rank_cd`; for the semantic method it is the similarity.
    `keys` ends with the chunk's id.
    """

    chunk_id: UUID
    score: float
    keys: SortKey


@dataclass(frozen=True)
class Contribution:
    """One method's part in placing a passage: its 1-based rank in that method's own order, and that
    method's own score (not a term of the fusion)."""

    method: FusionMethod
    rank: int
    score: float


@dataclass(frozen=True)
class Fused:
    """A passage after the fusion: the exact sum of its terms, the methods that placed it (keyword
    first), and its keys."""

    chunk_id: UUID
    fused: Fraction
    contributions: tuple[Contribution, ...]
    keys: SortKey

    @property
    def score(self) -> float:
        """The exact fused fraction as the nearest double, with no rounding (D-02)."""
        return float(self.fused)


@dataclass(frozen=True)
class HybridHit:
    """A passage of a hybrid answer: its fields, its fused score, and who placed it.

    `passage.highlights` and `passage.matched_terms` are used only when the keyword method placed
    the passage (D-08); for a passage that only the semantic method placed they are not part of the
    answer.
    """

    passage: PassageHit
    score: float
    contributions: tuple[Contribution, ...]


@dataclass(frozen=True)
class HybridResults:
    """A hybrid answer: the best passages, how many the fusion placed, the facts, the coverage."""

    items: list[HybridHit]
    total: int
    facts: FactResults
    coverage: Coverage
