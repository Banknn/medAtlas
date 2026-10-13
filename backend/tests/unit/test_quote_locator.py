"""Finding a model's quote in the source: exactly once, whitespace the only tolerance (ADR-0003)."""

import pytest

from medatlas.extraction.service.quote_locator import Located, locate_quote

TEXT = "The patient has type 2 diabetes mellitus and no chest pain."


def test_a_quote_that_occurs_once_gets_the_range_of_the_source_words() -> None:
    verdict = locate_quote("type 2 diabetes mellitus", TEXT)
    assert isinstance(verdict, Located)
    assert TEXT[verdict.start : verdict.end] == "type 2 diabetes mellitus"


def test_a_quote_that_is_not_in_the_text_is_not_found() -> None:
    assert locate_quote("type 1 diabetes mellitus", TEXT) == "not_found"


def test_a_quote_that_occurs_twice_is_ambiguous_and_no_occurrence_is_chosen() -> None:
    assert locate_quote("pain", "chest pain and back pain") == "ambiguous"


def test_overlapping_occurrences_count_as_more_than_one() -> None:
    assert locate_quote("aa", "aaa") == "ambiguous"


@pytest.mark.parametrize(
    "quote", ["Type 2 diabetes mellitus", "type 2 diabetes mellitus.", "type-2 diabetes mellitus"]
)
def test_case_punctuation_and_hyphens_are_not_forgiven(quote: str) -> None:
    assert locate_quote(quote, TEXT) == "not_found"


def test_runs_of_whitespace_may_differ_and_the_span_covers_the_source_whitespace() -> None:
    text = "History of type 2\n  diabetes   mellitus noted."
    verdict = locate_quote("type 2 diabetes mellitus", text)
    assert isinstance(verdict, Located)
    assert text[verdict.start : verdict.end] == "type 2\n  diabetes   mellitus"


def test_surrounding_whitespace_in_the_quote_is_not_part_of_the_span() -> None:
    verdict = locate_quote("  chest pain \n", TEXT)
    assert isinstance(verdict, Located)
    assert TEXT[verdict.start : verdict.end] == "chest pain"


@pytest.mark.parametrize("quote", ["", "   ", "\n\t"])
def test_a_blank_quote_is_not_found(quote: str) -> None:
    assert locate_quote(quote, TEXT) == "not_found"


def test_regular_expression_characters_in_a_quote_mean_only_themselves() -> None:
    text = "Pain (chest) [severe] a+b. Pain (chest) other."
    assert locate_quote("(chest) [severe]", text) == Located(start=5, end=21)
    assert locate_quote(".*", text) == "not_found"
    assert locate_quote("a+b.", text) == Located(start=22, end=26)


def test_a_quote_cannot_span_two_segments_because_it_is_checked_in_one() -> None:
    first, second = "No chest pain.", "Denies cough."
    assert locate_quote("chest pain. Denies cough.", first) == "not_found"
    assert locate_quote("chest pain. Denies cough.", second) == "not_found"
