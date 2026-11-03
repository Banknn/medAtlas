"""The chance baseline and the chance band of the M12 comparison: pure (specification v1, 5 to 8).

*The baseline* is the exact expected value of a metric when the passages are ranked in a uniformly
random order, from the numbers of relevant places and passages and the whole candidate universe of a
query, in exact fractions. *The band* is made of `K` deterministic permutations, each the passages
ordered by a SHA-256 digest, never by an interpreter's random generator or hash seed. *A position*
is above, inside, or below a band; *beats* is the owner's rule (EV-03) and nothing else. Nothing
here reads a database, a file, or the clock.
"""

import hashlib
import heapq
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from math import comb

from medatlas.evaluation.type.comparison import (
    METRICS,
    Band,
    ComparisonError,
    Exact,
    PassageKey,
    Position,
)
from medatlas.evaluation.type.retrieval import CUTOFFS

DOMAIN = b"medatlas-m12-chance-band-v1"
SEED = b"m12-comparison-1"
DRAWS = 10_000
DEPTH = max(CUTOFFS)
# lcm(1 .. DEPTH): a query's recall@k is found / min(k, P) and its MRR is 1 / rank, with k and the
# rank at most DEPTH, so every value of every permutation is a whole number of 1 / UNIT.
UNIT = math.lcm(*range(1, DEPTH + 1))
LOWER_PER_MILLE = 25  # the 2.5th percentile
UPPER_PER_MILLE = 975  # the 97.5th percentile


# --- the exact baseline (section 5) ---------------------------------------------------------------


def expected_recall(universe: int, places: Sequence[int], cutoff: int) -> Fraction:
    """E[recall@k] = sum over relevant places p of [1 - C(N - m_p, k) / C(N, k)] / min(k, P)."""
    k = min(cutoff, universe)
    if not places or k < 1:
        raise ComparisonError("a query without a relevant place has no baseline")
    hit = sum((1 - Fraction(comb(universe - m, k), comb(universe, k)) for m in places), Fraction(0))
    return hit / min(k, len(places))


def expected_mrr(universe: int, relevant: int, depth: int = DEPTH) -> Fraction:
    """E[MRR] = sum over r = 1 .. min(depth, N - M + 1) of (1 / r) * C(N - r, M - 1) / C(N, M)."""
    if relevant < 1 or relevant > universe:
        raise ComparisonError("a query without a relevant passage has no baseline")
    return sum(
        (
            Fraction(1, r) * Fraction(comb(universe - r, relevant - 1), comb(universe, relevant))
            for r in range(1, min(depth, universe - relevant + 1) + 1)
        ),
        Fraction(0),
    )


def no_hit_probability(universe: int, relevant: int, depth: int = DEPTH) -> Fraction:
    """P[no hit in the first `depth`] = C(N - M, depth) / C(N, depth), 0 if N - M < depth."""
    k = min(depth, universe)
    return Fraction(comb(universe - relevant, k), comb(universe, k))


def exact_of(universe: int, places: Sequence[int]) -> Exact:
    """The exact baseline of one query; `places` are its relevant passages in each place."""
    return Exact(
        recall={k: expected_recall(universe, places, k) for k in CUTOFFS},
        mrr=expected_mrr(universe, sum(places)),
        no_hit=no_hit_probability(universe, sum(places)),
    )


# --- the permutations (section 6) -----------------------------------------------------------------


def key_bytes(key: PassageKey) -> bytes:
    """The passage key `document key 0x1F segment path 0x1F start 0x1F end`, as UTF-8."""
    document, path, start, end = key
    for field in (document, path):
        if "\x00" in field or "\x1f" in field:
            raise ComparisonError("a passage key holds a separator byte")
    return "\x1f".join((document, path, str(start), str(end))).encode("utf-8")


def prefix_of(dataset: str, draw: int, query_id: str) -> "hashlib._Hash":
    """SHA-256 state after `DOMAIN 0x00 SEED 0x00 d 0x00 j 0x00 q 0x00`; the passage key follows."""
    for field in (dataset, query_id):
        if "\x00" in field:
            raise ComparisonError("a field of the hash input holds a separator byte")
    state = hashlib.sha256()
    state.update(
        b"\x00".join((DOMAIN, SEED, dataset.encode(), str(draw).encode(), query_id.encode()))
        + b"\x00"
    )
    return state


def digest_of(dataset: str, draw: int, query_id: str, key: PassageKey) -> bytes:
    state = prefix_of(dataset, draw, query_id)
    state.update(key_bytes(key))
    return state.digest()


def first_of_order(prefix: "hashlib._Hash", keys: Sequence[bytes], depth: int = DEPTH) -> list[int]:
    """The indexes of the first `depth` passages of the permutation: by digest, then key bytes."""
    scored = []
    for index, key in enumerate(keys):
        state = prefix.copy()
        state.update(key)
        scored.append((state.digest(), key, index))
    return [index for _, _, index in heapq.nsmallest(depth, scored)]


@dataclass(frozen=True)
class Universe:
    """The passages of a dataset (the same for every query) as the bytes of their keys."""

    keys: tuple[bytes, ...]


@dataclass(frozen=True)
class Relevance:
    """One query's relevant passages: index in the universe -> index of its place."""

    query_id: str
    place_of: Mapping[int, int]
    places: int


def metrics_of_order(order: Sequence[int], relevance: Relevance) -> dict[str, Fraction]:
    """recall@1, @5, @10 and MRR of one ranked list, with the definitions of `retrieval_eval`,
    as exact fractions: the strict rules of section 8 must not meet a rounding error."""
    out: dict[str, Fraction] = {}
    for k in CUTOFFS:
        found = {relevance.place_of[i] for i in order[:k] if i in relevance.place_of}
        out[f"recall@{k}"] = Fraction(len(found), min(k, relevance.places))
    first = next((r for r, i in enumerate(order, start=1) if i in relevance.place_of), None)
    out["mrr"] = Fraction(0) if first is None else Fraction(1, first)
    return out


def units_of_order(order: Sequence[int], relevance: Relevance) -> dict[str, int]:
    """The same values as whole numbers of 1 / UNIT, for the draws (fast, and exact)."""
    if len(order) > DEPTH:
        raise ComparisonError("a ranked list is longer than the depth the units are exact for")
    out: dict[str, int] = {}
    for k in CUTOFFS:
        found = {relevance.place_of[i] for i in order[:k] if i in relevance.place_of}
        out[f"recall@{k}"] = len(found) * (UNIT // min(k, relevance.places))
    first = next((r for r, i in enumerate(order, start=1) if i in relevance.place_of), None)
    out["mrr"] = 0 if first is None else UNIT // first
    return out


def draws_of(
    dataset: str, universe: Universe, queries: Sequence[Relevance], k_draws: int = DRAWS
) -> dict[str, dict[str, list[int]]]:
    """For every query and metric, its value under each of the `k_draws` permutations, in units
    of 1 / UNIT."""
    out: dict[str, dict[str, list[int]]] = {
        q.query_id: {metric: [] for metric in METRICS} for q in queries
    }
    for draw in range(1, k_draws + 1):
        for query in queries:
            order = first_of_order(prefix_of(dataset, draw, query.query_id), universe.keys)
            for metric, value in units_of_order(order, query).items():
                out[query.query_id][metric].append(value)
    return out


def class_draws(
    per_query: Mapping[str, Mapping[str, Sequence[int]]], members: Sequence[str]
) -> dict[str, list[int]]:
    """The draws of a class's mean, as the sum over its queries: the mean is the sum divided by
    `UNIT * len(members)`, which `band_of` is given as the denominator."""
    k_draws = len(next(iter(per_query.values()))[METRICS[0]])
    return {
        metric: [sum(per_query[q][metric][j] for q in members) for j in range(k_draws)]
        for metric in METRICS
    }


def _rank(count: int, per_mille: int) -> int:
    """The nearest rank ceil(count * per_mille / 1000), counting from 1, in whole numbers."""
    return max(1, -(-count * per_mille // 1000))


def band_of(draws: Sequence[int], denominator: int) -> Band:
    """The band from sorted draws (whole numbers over `denominator`): the values at ranks
    ceil(K * 0.025) and ceil(K * 0.975), as exact fractions."""

    def limits(part: Sequence[int]) -> tuple[Fraction, Fraction]:
        ordered = sorted(part)
        return (
            Fraction(ordered[_rank(len(ordered), LOWER_PER_MILLE) - 1], denominator),
            Fraction(ordered[_rank(len(ordered), UPPER_PER_MILLE) - 1], denominator),
        )

    if len(draws) < 2:
        raise ComparisonError("a band needs at least two draws")
    lower, upper = limits(draws)
    return Band(
        lower=lower,
        upper=upper,
        odd=limits(draws[0::2]),  # draws 1, 3, 5, ...
        even=limits(draws[1::2]),  # draws 2, 4, 6, ...
        mean_of_draws=Fraction(sum(draws), len(draws) * denominator),
    )


# --- where a value stands, and "beats" (section 8) ------------------------------------------------


def position(value: Fraction, band: Band) -> Position:
    if value > band.upper:
        return "above"
    if value < band.lower:
        return "below"
    return "inside"


def beats(a: Fraction, b: Fraction, band: Band) -> bool:
    """A beats B if and only if a > U, b > U, and a - b > h (strictly): the owner's EV-03 rule.
    Exact: 4/5 - 3/5 is not above 1/5, though 0.8 - 0.6 is above 0.2 in floating point."""
    return a > band.upper and b > band.upper and (a - b) > band.half_width
