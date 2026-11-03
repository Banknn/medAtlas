"""Reciprocal rank fusion of the keyword list and the semantic list (ADR-0025 D7; D-01 to D-04).

No database: passages are built by hand with the keys that order them. What must hold: the fused
score is the exact sum of `1 / (60 + rank)`; the order is that score, descending, then the keys of
ADR-0024 D5 as amended; the score as a number keeps every possible exact value distinct and in
order; a passage both methods place appears once; a passage beyond the depth of every list is never
fused; and each contribution carries its method's own rank and own score.
"""

import itertools
from datetime import UTC, datetime, timedelta
from fractions import Fraction
from uuid import UUID

import pytest

from medatlas.search.service.fusion import fuse, rrf_term, semantic_placements
from medatlas.search.type.hybrid import FUSION_DEPTH, RRF_CONSTANT, Placed
from medatlas.search.type.search import MAX_LIMIT
from medatlas.search.type.semantic import RankedPassage, SortKey

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def uid(n: int) -> UUID:
    return UUID(int=n)


def keys_of(
    n: int,
    *,
    created: int = 0,
    version: int = 1,
    ordinal: int = 0,
    start: int = 0,
    digest: str = "a" * 64,
) -> SortKey:
    return (T0 + timedelta(days=created), version, ordinal, start, digest, uid(n))


def placed(n: int, score: float = 0.5, **keys: int | str) -> Placed:
    return Placed(chunk_id=uid(n), score=score, keys=keys_of(n, **keys))  # type: ignore[arg-type]


def placed_with(n: int, keys: dict[str, object]) -> Placed:
    """A passage whose keys are given by name (a test varies them one at a time)."""
    return Placed(chunk_id=uid(n), score=0.5, keys=keys_of(n, **keys))  # type: ignore[arg-type]


def ids(result: list) -> list[int]:  # type: ignore[type-arg]
    return [item.chunk_id.int for item in result]


# --- the parameters are frozen (D-01) --------------------------------------------------------


def test_the_constant_and_the_depth_are_the_ones_the_owner_accepted() -> None:
    assert RRF_CONSTANT == 60
    assert FUSION_DEPTH == 100


def test_the_depth_is_at_least_the_largest_limit_a_request_may_ask_for() -> None:
    assert FUSION_DEPTH >= MAX_LIMIT


# --- the formula and the worked case of D7 --------------------------------------------------------


def test_a_term_is_one_over_the_constant_plus_the_rank() -> None:
    assert rrf_term(1) == Fraction(1, 61)
    assert rrf_term(100) == Fraction(1, 160)
    assert rrf_term(3, constant=10) == Fraction(1, 13)
    with pytest.raises(ValueError, match="starts at 1"):
        rrf_term(0)


def test_the_worked_case_of_the_adr() -> None:
    # keyword [A, C], semantic [B, D, A]: A is keyword 1 and semantic 3; B semantic 1; C keyword 2;
    # D semantic 2. C and D both score 1/62 and tie, so the keys decide (C is the earlier document).
    a, b, c, d = 1, 2, 3, 4
    result = fuse(
        [placed(a), placed(c, created=0)],
        [placed(b), placed(d, created=5), placed(a)],
    )
    assert ids(result) == [a, b, c, d]
    by_id = {item.chunk_id.int: item for item in result}
    assert by_id[a].fused == Fraction(1, 61) + Fraction(1, 63)
    assert by_id[b].fused == Fraction(1, 61)
    assert by_id[c].fused == by_id[d].fused == Fraction(1, 62)


def test_the_tie_of_the_worked_case_goes_the_other_way_when_the_keys_say_so() -> None:
    a, b, c, d = 1, 2, 3, 4
    result = fuse(
        [placed(a), placed(c, created=9)],
        [placed(b), placed(d, created=1), placed(a)],
    )
    assert ids(result) == [a, b, d, c]


def test_the_fused_score_is_the_exact_fraction_converted_once_without_rounding() -> None:
    result = fuse([placed(1)], [placed(2), placed(1)])
    top = result[0]
    exact = Fraction(1, 61) + Fraction(1, 62)
    assert top.fused == exact
    assert top.score == float(exact)
    assert top.score != round(top.score, 6)  # nothing was rounded
    assert top.score != round(top.score, 9)


# --- every possible score survives the conversion (D-02) ------------------------------------------


def all_possible_fused_values() -> list[Fraction]:
    singles = {rrf_term(rank) for rank in range(1, FUSION_DEPTH + 1)}
    pairs = {
        rrf_term(first) + rrf_term(second)
        for first in range(1, FUSION_DEPTH + 1)
        for second in range(1, FUSION_DEPTH + 1)
    }
    return sorted(singles | pairs)


def test_the_possible_fused_values_are_the_ones_the_analysis_counted() -> None:
    # Describes k = 60 and depth 100. A change of P-10 or P-11 changes these numbers, and must redo
    # the analysis behind them (planning record 6.30) before it can be accepted.
    values = all_possible_fused_values()
    assert len(values) == 5078
    assert min(b - a for a, b in itertools.pairwise(values)) == Fraction(1, 410851370)


def test_converting_to_a_double_keeps_every_pair_of_possible_scores_distinct_and_in_order() -> None:
    values = all_possible_fused_values()  # in exact order, smallest first
    doubles = [float(value) for value in values]
    assert all(a < b for a, b in itertools.pairwise(doubles))  # strictly increasing
    # every pair, not only the neighbours: 12.9 million comparisons
    assert all(a < b for a, b in itertools.combinations(doubles, 2))


def test_equal_fused_scores_are_exact_ties_and_only_those() -> None:
    first = [placed(n) for n in range(1, 40)]
    second = [placed(n) for n in range(30, 70)]
    result = fuse(first, second)
    for left, right in itertools.pairwise(result):
        assert left.score >= right.score
        assert (left.score == right.score) == (left.fused == right.fused)


# --- the order is the fused score, then the keys of ADR-0024 D5 -------------------------------


KEYS: list[tuple[str, object, object]] = [
    ("created", 0, 9),
    ("version", 1, 9),
    ("ordinal", 0, 9),
    ("start", 0, 99),
    ("digest", "0" * 64, "f" * 64),
]


@pytest.mark.parametrize("position", range(len(KEYS)))
def test_passages_with_the_same_fused_score_are_ordered_by_one_key_at_a_time(
    position: int,
) -> None:
    name, small, large = KEYS[position]
    # the same rank in two lists gives the same score: 1/61 each
    early = placed_with(1, {name: small})
    late = placed_with(2, {name: large})
    for keyword, semantic in (([early], [late]), ([late], [early])):
        assert ids(fuse(keyword, semantic)) == [1, 2]


@pytest.mark.parametrize("position", range(len(KEYS)))
def test_an_earlier_key_decides_before_every_later_key(position: int) -> None:
    name, small, large = KEYS[position]
    first: dict[str, object] = {name: small}
    second: dict[str, object] = {name: large}
    for later, _, bigger in KEYS[position + 1 :]:
        first[later] = bigger
    for keyword, semantic in (
        ([placed_with(1, first)], [placed_with(2, second)]),
        ([placed_with(2, second)], [placed_with(1, first)]),
    ):
        assert ids(fuse(keyword, semantic)) == [1, 2]


def test_the_chunk_id_is_the_last_key() -> None:
    assert ids(fuse([placed(2)], [placed(1)])) == [1, 2]


def test_a_better_fused_score_beats_better_keys() -> None:
    worse_score_better_keys = placed(1, created=0)
    better_score_worse_keys = placed(2, created=99)
    result = fuse([better_score_worse_keys, worse_score_better_keys], [])
    assert ids(result) == [2, 1]


def test_a_passage_ranked_first_in_one_list_beats_one_ranked_last_in_both() -> None:
    first_in_one = placed(1)
    last_in_both = [placed(n + 10) for n in range(FUSION_DEPTH - 1)] + [placed(2)]
    other = [placed(n + 200) for n in range(FUSION_DEPTH - 1)] + [placed(2)]
    result = fuse([first_in_one, *last_in_both[:-1]], [*other[:-1], placed(2)])
    assert result[0].chunk_id == uid(1)


# --- one passage in two lists ---------------------------------------------------------------------


def test_a_passage_that_both_methods_place_is_merged_into_one_with_two_contributions() -> None:
    result = fuse([placed(1, 0.42), placed(2, 0.30)], [placed(3, 0.99), placed(1, 0.91)])
    assert len(result) == 3
    merged = next(item for item in result if item.chunk_id == uid(1))
    assert [(c.method, c.rank, c.score) for c in merged.contributions] == [
        ("keyword", 1, 0.42),
        ("semantic", 2, 0.91),
    ]
    assert merged.fused == Fraction(1, 61) + Fraction(1, 62)


def test_contributions_list_the_keyword_method_first_whatever_the_ranks() -> None:
    result = fuse([placed(1, 0.1), placed(9), placed(8), placed(7)], [placed(1, 0.9)])
    (merged,) = [item for item in result if item.chunk_id == uid(1)]
    assert [c.method for c in merged.contributions] == ["keyword", "semantic"]
    assert [c.rank for c in merged.contributions] == [1, 1]


def test_each_contribution_carries_its_own_methods_score_not_a_term_of_the_fusion() -> None:
    result = fuse([placed(1, 7.25)], [placed(2, -0.125)])
    by_id = {item.chunk_id.int: item for item in result}
    assert by_id[1].contributions[0].score == 7.25
    assert by_id[2].contributions[0].score == -0.125
    assert by_id[1].score == float(Fraction(1, 61))  # the fused score is separate


def test_a_passage_that_only_one_method_places_has_one_contribution() -> None:
    result = fuse([placed(1)], [placed(2)])
    assert [len(item.contributions) for item in result] == [1, 1]
    assert {item.contributions[0].method for item in result} == {"keyword", "semantic"}


# --- the total, the empty halves, and the depth ---------------------------------------------------


def test_the_number_of_passages_is_the_number_of_distinct_passages_not_of_placements() -> None:
    result = fuse([placed(n) for n in range(1, 6)], [placed(n) for n in range(1, 6)])
    assert len(result) == 5  # ten placements, five passages
    result = fuse([placed(n) for n in range(1, 6)], [placed(n) for n in range(4, 9)])
    assert len(result) == 8  # three of them are in both lists


def test_a_list_with_nothing_in_it_leaves_the_other_list_in_its_own_order() -> None:
    keyword = [placed(n) for n in range(1, 8)]
    assert ids(fuse(keyword, [])) == list(range(1, 8))
    assert ids(fuse([], keyword)) == list(range(1, 8))
    assert fuse([], []) == []


def test_a_list_with_nothing_in_it_still_counts_what_the_other_placed() -> None:
    result = fuse([], [placed(n) for n in range(1, 4)])
    assert [item.contributions[0].method for item in result] == ["semantic"] * 3
    assert [item.contributions[0].rank for item in result] == [1, 2, 3]


def test_a_passage_beyond_the_depth_of_every_list_is_never_fused() -> None:
    keyword = [placed(n) for n in range(1, FUSION_DEPTH + 4)]
    semantic = [placed(n + 1000) for n in range(1, FUSION_DEPTH + 4)]
    result = fuse(keyword, semantic)
    assert len(result) == 2 * FUSION_DEPTH
    placed_ids = set(ids(result))
    assert uid(FUSION_DEPTH + 1).int not in placed_ids
    assert uid(1000 + FUSION_DEPTH + 1).int not in placed_ids


def test_rank_101_in_both_lists_is_not_fused_even_though_it_would_beat_rank_100_alone() -> None:
    # 2/161 is more than 1/160, so the fusion is an approximation of the fusion over full lists.
    both = placed(500)
    keyword = [placed(n) for n in range(1, FUSION_DEPTH + 1)] + [both]
    semantic = [placed(n + 1000) for n in range(1, FUSION_DEPTH + 1)] + [both]
    assert Fraction(2, 161) > Fraction(1, 160)
    assert uid(500).int not in ids(fuse(keyword, semantic))


def test_the_depth_and_the_constant_can_be_given_to_the_function_for_a_test() -> None:
    result = fuse([placed(1), placed(2), placed(3)], [], depth=2, constant=1)
    assert ids(result) == [1, 2]
    assert result[0].fused == Fraction(1, 2)


# --- input that the two methods cannot produce ----------------------------------------------------


def test_a_passage_twice_in_one_list_is_refused() -> None:
    with pytest.raises(ValueError, match="twice in the keyword list"):
        fuse([placed(1), placed(1)], [])


def test_a_passage_with_two_sets_of_keys_is_refused() -> None:
    with pytest.raises(ValueError, match="two sets of keys"):
        fuse([placed(1, created=0)], [placed(1, created=1)])


def test_keys_that_do_not_end_with_the_passages_own_id_are_refused() -> None:
    wrong = Placed(chunk_id=uid(1), score=0.1, keys=keys_of(2))
    with pytest.raises(ValueError, match="end with its own id"):
        fuse([wrong], [])


def test_the_function_does_not_change_its_input_and_gives_the_same_answer_again() -> None:
    keyword = [placed(n) for n in range(1, 6)]
    semantic = [placed(n) for n in range(3, 9)]
    before = (list(keyword), list(semantic))
    assert fuse(keyword, semantic) == fuse(keyword, semantic)
    assert (keyword, semantic) == before


# --- from the semantic scan -----------------------------------------------------------------------


def test_the_semantic_list_is_the_ranked_passages_with_their_similarity_as_their_score() -> None:
    ranked = [
        RankedPassage(chunk_id=uid(1), similarity=0.912345, keys=keys_of(1)),
        RankedPassage(chunk_id=uid(2), similarity=0.5, keys=keys_of(2)),
    ]
    assert semantic_placements(ranked) == [
        Placed(chunk_id=uid(1), score=0.912345, keys=keys_of(1)),
        Placed(chunk_id=uid(2), score=0.5, keys=keys_of(2)),
    ]
