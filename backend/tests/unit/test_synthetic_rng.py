"""The generator's random source: the same numbers on every machine, and independent streams."""

import pytest

from medatlas.synthetic.service.rng import Rng


def test_the_same_seed_and_path_give_the_same_numbers() -> None:
    first = [Rng(7, "subject", "1").below(1000) for _ in range(5)]
    second = [Rng(7, "subject", "1").below(1000) for _ in range(5)]
    assert first == second


def test_the_numbers_are_pinned_so_a_platform_or_version_change_would_show() -> None:
    """Literal values: SplitMix64 on integers has no floating point and no library version in it."""
    rng = Rng(1, "pin")
    assert [rng.below(1_000_000) for _ in range(5)] == [904332, 545234, 87602, 545283, 208141]


def test_a_different_seed_or_path_gives_other_numbers() -> None:
    base = [Rng(1, "a").below(10**9) for _ in range(1)]
    assert base != [Rng(2, "a").below(10**9)]
    assert base != [Rng(1, "b").below(10**9)]


def test_a_child_stream_does_not_depend_on_how_much_its_parent_has_used() -> None:
    parent = Rng(5, "p")
    expected = parent.child("document", "2").between(1, 10**6)
    other = Rng(5, "p")
    for _ in range(50):
        other.below(100)
    assert other.child("document", "2").between(1, 10**6) == expected


def test_below_stays_in_range_and_reaches_every_value() -> None:
    rng = Rng(3, "range")
    seen = {rng.below(6) for _ in range(500)}
    assert seen == {0, 1, 2, 3, 4, 5}


def test_between_includes_both_ends() -> None:
    rng = Rng(3, "between")
    seen = {rng.between(4, 6) for _ in range(300)}
    assert seen == {4, 5, 6}


def test_chance_is_never_and_always_at_the_ends() -> None:
    rng = Rng(9, "chance")
    assert not any(rng.chance(0) for _ in range(200))
    assert all(rng.chance(100) for _ in range(200))


def test_sample_gives_distinct_items_and_no_more_than_there_are() -> None:
    rng = Rng(11, "sample")
    picked = rng.sample(list("abcdef"), 4)
    assert len(picked) == len(set(picked)) == 4
    assert sorted(rng.sample([1, 2], 5)) == [1, 2]


def test_a_bound_below_one_is_refused() -> None:
    with pytest.raises(ValueError, match="positive bound"):
        Rng(1).below(0)
    with pytest.raises(ValueError, match="low <= high"):
        Rng(1).between(3, 2)
