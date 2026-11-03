"""The chance baseline and the chance band of the M12 comparison (specification v1, 5 to 8): pure.

The exact formulas are checked against an exhaustive count over every order of a small universe
(the evidence of the specification), against its worked examples, and the construction of the
permutations against the digests the specification prints. The rule of "beats" is checked with the
bands of its table of small classes. Nothing here reads a database, a file, or the clock.
"""

import itertools
import random
from fractions import Fraction

import pytest

from medatlas.evaluation.service import chance
from medatlas.evaluation.service.retrieval_eval import score_query
from medatlas.evaluation.type.comparison import Band, ComparisonError
from medatlas.evaluation.type.retrieval import LabelledQuery, Place


def groupings(total: int) -> list[tuple[int, ...]]:
    """Every way to split up to `total` relevant passages into one to three places, in any order."""
    found: set[tuple[int, ...]] = set()
    for places in (1, 2, 3):
        for sizes in itertools.product(range(1, total + 1), repeat=places):
            if sum(sizes) <= total:
                found.add(sizes)
    return sorted(found)


def brute(universe: int, sizes: tuple[int, ...], cutoff: int, depth: int) -> tuple[Fraction, ...]:
    """The mean of recall@cutoff and MRR, and the share of orders with no hit, over all orders."""
    place_of = {
        i: p for p, size in enumerate(sizes) for i in range(sum(sizes[:p]), sum(sizes[: p + 1]))
    }
    recall = Fraction(0)
    mrr = Fraction(0)
    none = 0
    orders = list(itertools.permutations(range(universe)))
    for order in orders:
        found = {place_of[i] for i in order[:cutoff] if i in place_of}
        recall += Fraction(len(found), min(cutoff, len(sizes)))
        first = next((r for r, i in enumerate(order[:depth], 1) if i in place_of), None)
        mrr += Fraction(1, first) if first else 0
        none += first is None
    return recall / len(orders), mrr / len(orders), Fraction(none, len(orders))


@pytest.mark.parametrize("universe", [1, 2, 3, 4, 5, 6])
def test_the_exact_formulas_equal_an_exhaustive_count_over_every_order(universe: int) -> None:
    for sizes in groupings(universe):
        for depth in range(1, universe + 1):
            for cutoff in range(1, universe + 1):
                recall, mrr, none = brute(universe, sizes, cutoff, depth)
                assert chance.expected_recall(universe, sizes, cutoff) == recall
                assert chance.expected_mrr(universe, sum(sizes), depth) == mrr
                assert chance.no_hit_probability(universe, sum(sizes), depth) == none


@pytest.mark.parametrize(
    ("sizes", "recalls", "mrr", "no_hit"),
    [
        ((1,), ("1/140", "1/28", "1/14"), 0.020921, "13/14"),
        ((1, 1), ("1/70", "1/28", "1/14"), 0.041116, "1677/1946"),
        ((2,), ("1/70", "137/1946", "269/1946"), 0.041116, "1677/1946"),
        ((3, 1), ("1/35", "6257/89516", "12179/89516"), 0.079461, None),
    ],
)
def test_the_worked_examples_of_the_specification(
    sizes: tuple[int, ...], recalls: tuple[str, ...], mrr: float, no_hit: str | None
) -> None:
    exact = chance.exact_of(140, sizes)
    assert [exact.recall[k] for k in (1, 5, 10)] == [Fraction(r) for r in recalls]
    assert round(float(exact.mrr), 6) == mrr
    if no_hit is not None:
        assert exact.no_hit == Fraction(no_hit)
    else:
        assert round(float(exact.no_hit), 6) == 0.740976


def test_a_query_without_a_relevant_passage_has_no_baseline() -> None:
    with pytest.raises(ComparisonError):
        chance.expected_recall(140, [], 5)
    with pytest.raises(ComparisonError):
        chance.expected_mrr(140, 0)


# --- the permutations -------------------------------------------------------------------------

DATASET = "synthetic-seed1-6x4-noise0"


def test_the_digests_are_the_ones_the_specification_prints() -> None:
    key = ("note-a", "p1", 0, 120)
    first = chance.digest_of(DATASET, 1, "m12-q001", key).hex()
    second = chance.digest_of(DATASET, 2, "m12-q001", key).hex()
    assert first == "a4c7666b6a65f3f6a64f05ef633fa00e4947202fe245ae513ba8c4f78269e622"
    assert second == "224210d4a82ea6c652edd781499c1fc4bfe614a392bf596233b82203a827f5a9"


def test_the_three_passages_of_the_illustration_are_ordered_as_the_specification_says() -> None:
    keys = [("note-a", "p1", 0, 120), ("note-a", "p2", 0, 80), ("note-b", "p1", 0, 95)]
    order = chance.first_of_order(
        chance.prefix_of(DATASET, 1, "m12-q001"), [chance.key_bytes(k) for k in keys]
    )
    assert [keys[i] for i in order] == [
        ("note-b", "p1", 0, 95),
        ("note-a", "p1", 0, 120),
        ("note-a", "p2", 0, 80),
    ]


def test_the_key_is_the_stable_names_and_offsets_and_a_separator_in_a_field_fails() -> None:
    assert chance.key_bytes(("note-a", "p1", 0, 120)) == b"note-a\x1fp1\x1f0\x1f120"
    for bad in (("a\x00", "p1", 0, 1), ("a", "p\x1f1", 0, 1)):
        with pytest.raises(ComparisonError):
            chance.key_bytes(bad)
    with pytest.raises(ComparisonError):
        chance.prefix_of("d\x00", 1, "q")


def test_the_draws_are_the_same_every_time_and_differ_by_query_and_draw() -> None:
    universe = chance.Universe(tuple(chance.key_bytes(("n", f"p{i}", 0, 5)) for i in range(30)))
    query_a = chance.Relevance("a", {0: 0, 1: 1}, 2)
    query_b = chance.Relevance("b", {0: 0, 1: 1}, 2)
    first = chance.draws_of(DATASET, universe, [query_a, query_b], 60)
    assert chance.draws_of(DATASET, universe, [query_a, query_b], 60) == first
    assert first["a"] != first["b"]  # q is in the key: a different order for each query
    assert len(set(first["a"]["recall@10"])) > 1


def test_the_mean_of_the_draws_agrees_with_the_exact_baseline_within_the_error() -> None:
    universe = chance.Universe(tuple(chance.key_bytes(("n", f"p{i}", 0, 5)) for i in range(12)))
    query = chance.Relevance("a", {0: 0, 1: 0, 2: 1}, 2)  # places of 2 and 1 passages
    series = chance.draws_of(DATASET, universe, [query], 4000)["a"]
    exact = chance.exact_of(12, (2, 1))
    for k in (1, 5, 10):
        mean = sum(series[f"recall@{k}"]) / (4000 * chance.UNIT)
        assert mean == pytest.approx(float(exact.recall[k]), abs=0.03)
    assert sum(series["mrr"]) / (4000 * chance.UNIT) == pytest.approx(float(exact.mrr), abs=0.03)


def test_a_unit_is_a_whole_number_for_every_denominator_a_value_can_have() -> None:
    assert chance.UNIT == 2520
    assert all(chance.UNIT % d == 0 for d in range(1, 11))


def test_the_draws_in_units_are_the_exact_metrics_times_the_unit() -> None:
    rng = random.Random(3)  # noqa: S311  (a fixed seed for a repeatable test)
    relevance = chance.Relevance("q", {0: 0, 1: 0, 2: 1, 3: 2, 4: 2}, 3)
    for _ in range(300):
        order = rng.sample(range(40), rng.randint(0, 10))
        exact = chance.metrics_of_order(order, relevance)
        units = chance.units_of_order(order, relevance)
        assert {m: Fraction(u, chance.UNIT) for m, u in units.items()} == exact
    with pytest.raises(ComparisonError):
        chance.units_of_order(list(range(11)), relevance)


def test_the_metrics_of_an_order_are_those_of_the_retrieval_evaluation() -> None:
    """One definition for the methods and for chance: `score_query` and `metrics_of_order` agree."""
    rng = random.Random(7)  # noqa: S311  (a fixed seed for a repeatable test)
    passages = [
        (f"doc{d}", f"p{p}", 10 * i, 10 * i + 9)
        for d in range(3)
        for p in range(2)
        for i in range(5)
    ]
    relevant: dict[Place, tuple[tuple[int, int], ...]] = {
        Place("doc0", "p0"): ((5, 25),),  # overlaps the pieces 0, 1, 2 of that place
        Place("doc1", "p1"): ((0, 9),),  # the piece 0
    }
    place_index = {Place("doc0", "p0"): 0, Place("doc1", "p1"): 1}
    place_of = {}
    for i, (doc, path, start, end) in enumerate(passages):
        place = Place(doc, path)
        if place in relevant and any(
            start < r_end and r_start < end for r_start, r_end in relevant[place]
        ):
            place_of[i] = place_index[place]
    relevance = chance.Relevance("q", place_of, len(relevant))
    query = LabelledQuery(kind="conditions", words="x", relevant=relevant)
    for _ in range(200):
        order = rng.sample(range(len(passages)), 10)
        score = score_query(
            query,
            [
                (Place(passages[i][0], passages[i][1]), passages[i][2], passages[i][3])
                for i in order
            ],
        )
        got = chance.metrics_of_order(order, relevance)
        for k in (1, 5, 10):
            assert float(got[f"recall@{k}"]) == score.found_at[k] / min(len(relevant), k)
        assert float(got["mrr"]) == (1 / score.first_rank if score.first_rank else 0.0)


# --- the band, and where a value stands -------------------------------------------------------


def test_the_percentiles_are_the_nearest_ranks_in_whole_numbers() -> None:
    assert chance._rank(10_000, chance.LOWER_PER_MILLE) == 250
    assert chance._rank(10_000, chance.UPPER_PER_MILLE) == 9_750
    assert chance._rank(5_000, chance.LOWER_PER_MILLE) == 125
    assert chance._rank(7, chance.LOWER_PER_MILLE) == 1
    assert chance._rank(7, chance.UPPER_PER_MILLE) == 7


def test_the_band_takes_the_values_at_the_nearest_ranks_and_halves_are_odd_and_even_draws() -> None:
    band = chance.band_of(list(range(1, 10_001)), 1)
    assert (band.lower, band.upper) == (Fraction(250), Fraction(9_750))
    assert band.half_width == Fraction(4_750)
    assert band.odd == (Fraction(249), Fraction(9_749))  # draws 1, 3, 5, ...
    assert band.even == (Fraction(250), Fraction(9_750))  # draws 2, 4, 6, ...
    assert band.halves_agree is False  # they differ in the third decimal
    assert band.mean_of_draws == Fraction(10_001, 2)
    with pytest.raises(ComparisonError):
        chance.band_of([1], 1)


def test_the_limits_are_fractions_of_the_denominator_of_the_draws() -> None:
    band = chance.band_of([0, 1, 2, 3] * 250, 3 * chance.UNIT)  # 1000 draws of a class of three
    assert (band.lower, band.upper) == (Fraction(0), Fraction(3, 3 * chance.UNIT))
    assert band.mean_of_draws == Fraction(1500, 1000 * 3 * chance.UNIT)


def test_the_halves_agree_when_the_limits_agree_to_three_decimals() -> None:
    zero, half, tiny, mean = Fraction(0), Fraction(1, 2), Fraction(4, 10_000), Fraction(1, 10)
    assert Band(zero, half, (zero, half), (tiny, half - tiny), mean).halves_agree is True
    assert Band(zero, half, (zero, half), (zero, Fraction(2, 5)), mean).halves_agree is False


def band_of_class(upper: Fraction) -> Band:
    zero = Fraction(0)
    return Band(zero, upper, (zero, upper), (zero, upper), zero)


def test_a_position_is_above_inside_or_below_with_the_limits_inside() -> None:
    tenth = Fraction(1, 10)
    band = Band(tenth, 4 * tenth, (tenth, 4 * tenth), (tenth, 4 * tenth), 2 * tenth)
    values = [Fraction(5, 100), tenth, Fraction(25, 100), 4 * tenth, Fraction(41, 100)]
    assert [chance.position(v, band) for v in values] == [
        "below",
        "inside",
        "inside",
        "inside",
        "above",
    ]


def hits_of(size: int) -> list[Fraction]:
    return [Fraction(hits, size) for hits in range(size + 1)]


def winners(band: Band, size: int) -> list[tuple[Fraction, Fraction]]:
    return [(a, b) for a in hits_of(size) for b in hits_of(size) if chance.beats(a, b, band)]


def test_beats_needs_both_above_and_a_difference_above_half_the_width() -> None:
    # three queries: band [0, 1/3], h = 1/6
    assert winners(band_of_class(Fraction(1, 3)), 3) == [(Fraction(1), Fraction(2, 3))]


def test_a_class_of_four_queries_can_never_show_beats() -> None:
    # [0, 1/2], h = 1/4: both need at least 3 of 4, so a - b <= 1/4, which is not above h
    assert winners(band_of_class(Fraction(1, 2)), 4) == []


def test_a_class_of_five_queries_has_one_pair() -> None:
    # [0, 2/5], h = 1/5: 5/5 against 3/5 only; 4/5 against 3/5 is exactly h, not above it
    assert winners(band_of_class(Fraction(2, 5)), 5) == [(Fraction(1), Fraction(3, 5))]


def test_a_difference_of_exactly_the_half_width_is_not_above_it_though_floats_say_it_is() -> None:
    assert 0.8 - 0.6 > 0.2  # the rounding error this rule must not meet
    band = band_of_class(Fraction(2, 5))
    assert chance.beats(Fraction(4, 5), Fraction(3, 5), band) is False
    assert chance.beats(Fraction(5, 5), Fraction(3, 5), band) is True
