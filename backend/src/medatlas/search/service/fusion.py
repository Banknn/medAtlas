"""Reciprocal rank fusion of the keyword list and the semantic list (ADR-0025 D7; D-01 to D-04).

Pure: no database, no clock, no randomness. Each method hands over its passages in its own order,
and a passage's rank is its 1-based position in that list, cut at `FUSION_DEPTH` (P-11). The fused
score of a passage is the sum, over the methods that placed it, of `1 / (RRF_CONSTANT + rank)`
(P-10), computed with **exact fractions**. The order is the fused score, descending, then the keys
of ADR-0024 D5 as amended, ascending, so no two passages tie.

The score that is returned is the exact fraction converted once to the nearest double, with no
decimal rounding (D-02). For k = 60 and depth 100 there are 5,078 possible fused values, and the
conversion keeps all of them distinct and in order (a test proves it over every rank pair); the
statement is about those two values only, and a change of either one must redo that test.

The number of passages returned is the number of distinct passages that either method placed within
its depth (D-03), at most twice the depth. A passage that both methods placed appears once, with a
contribution from each, keyword first (D-04).
"""

from collections.abc import Sequence
from fractions import Fraction
from uuid import UUID

from medatlas.search.type.hybrid import (
    FUSION_DEPTH,
    RRF_CONSTANT,
    Contribution,
    Fused,
    FusionMethod,
    Placed,
)
from medatlas.search.type.semantic import RankedPassage


def rrf_term(rank: int, constant: int = RRF_CONSTANT) -> Fraction:
    """The term that a passage of this 1-based rank adds to its fused score."""
    if rank < 1:
        raise ValueError("a rank starts at 1")
    return Fraction(1, constant + rank)


def semantic_placements(ranked: Sequence[RankedPassage]) -> list[Placed]:
    """The semantic list for the fusion: the passages as `semantic_rank.rank` ordered them, each
    with its similarity as its own score."""
    return [Placed(chunk_id=r.chunk_id, score=r.similarity, keys=r.keys) for r in ranked]


def fuse(
    keyword: Sequence[Placed],
    semantic: Sequence[Placed],
    *,
    depth: int = FUSION_DEPTH,
    constant: int = RRF_CONSTANT,
) -> list[Fused]:
    """The passages that either list places within `depth`, best first.

    Raises `ValueError` for input that cannot come from the two methods: a passage twice in one
    list, keys that do not end with the passage's own id, or one passage with two sets of keys.
    """
    found: dict[UUID, Fused] = {}
    lists: tuple[tuple[FusionMethod, Sequence[Placed]], ...] = (
        ("keyword", keyword[:depth]),
        ("semantic", semantic[:depth]),
    )
    for method, placed in lists:
        _add(found, method, placed, constant)
    return sorted(found.values(), key=lambda item: (-item.fused, item.keys))


def _add(
    found: dict[UUID, Fused], method: FusionMethod, placed: Sequence[Placed], constant: int
) -> None:
    in_this_list: set[UUID] = set()
    for rank, item in enumerate(placed, start=1):
        if item.keys[-1] != item.chunk_id:
            raise ValueError("the keys of a passage must end with its own id")
        if item.chunk_id in in_this_list:
            raise ValueError(f"a passage appears twice in the {method} list")
        in_this_list.add(item.chunk_id)
        contribution = Contribution(method=method, rank=rank, score=item.score)
        term = rrf_term(rank, constant)
        earlier = found.get(item.chunk_id)
        if earlier is None:
            found[item.chunk_id] = Fused(
                chunk_id=item.chunk_id,
                fused=term,
                contributions=(contribution,),
                keys=item.keys,
            )
            continue
        if earlier.keys != item.keys:
            raise ValueError("a passage has two sets of keys")
        found[item.chunk_id] = Fused(
            chunk_id=item.chunk_id,
            fused=earlier.fused + term,
            contributions=(*earlier.contributions, contribution),
            keys=earlier.keys,
        )
