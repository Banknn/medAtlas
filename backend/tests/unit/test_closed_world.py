"""A model may cite only ids that were in its prompt (ADR-0003)."""

from uuid import uuid4

from medatlas.ai.service.closed_world import find_unknown_ids


def test_ids_that_were_supplied_are_accepted() -> None:
    first, second = str(uuid4()), str(uuid4())
    assert find_unknown_ids([first, second, first], {first, second}) == []


def test_an_id_that_was_not_supplied_is_unknown_even_if_it_looks_real() -> None:
    supplied = [str(uuid4()), str(uuid4())]
    invented = str(uuid4())
    assert find_unknown_ids([supplied[0], invented], supplied) == [invented]


def test_each_unknown_id_is_reported_once_in_the_order_first_cited() -> None:
    assert find_unknown_ids(["b", "a", "b", "c", "a"], ["z"]) == ["b", "a", "c"]


def test_a_near_match_is_not_a_match() -> None:
    supplied = ["3F2504E0-4F89-41D3-9A0C-0305E82C3301"]
    assert find_unknown_ids(["3f2504e0-4f89-41d3-9a0c-0305e82c3301"], supplied) == [
        "3f2504e0-4f89-41d3-9a0c-0305e82c3301"
    ]
    assert find_unknown_ids([" " + supplied[0]], supplied) == [" " + supplied[0]]
    assert find_unknown_ids([supplied[0][:-1]], supplied) == [supplied[0][:-1]]


def test_nothing_cited_means_nothing_unknown() -> None:
    assert find_unknown_ids([], ["a"]) == []
    assert find_unknown_ids([], []) == []


def test_citing_anything_when_nothing_was_supplied_is_unknown() -> None:
    assert find_unknown_ids(["a"], []) == ["a"]
