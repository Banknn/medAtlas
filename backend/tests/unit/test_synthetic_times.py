"""The generator writes dates and says what they mean; the pipeline's resolver must agree.

`times.py` works the meaning out from the calendar on its own, never by calling the resolver. These
tests are where the two meet: for every form and a grid of dates, the key's answer must be what the
resolver returns for the same words.
"""

from datetime import date

import pytest

from medatlas.extraction.service.temporal_resolver import resolve
from medatlas.extraction.type.golden import ExpectedTime
from medatlas.extraction.type.temporal import Anchor
from medatlas.synthetic.service import times
from medatlas.synthetic.service.times import DateForm, DocDate

DAYS = [
    date(2021, 1, 1),
    date(2022, 2, 28),
    date(2024, 2, 29),
    date(2023, 12, 31),
    date(2024, 7, 4),
]
FORMS: list[DateForm] = ["iso", "day_month_year", "month_day_year", "month_year", "year"]


def _agrees(expected: ExpectedTime, anchor: Anchor | None) -> bool:
    assert expected.expression is not None
    got = resolve(expected.expression, anchor)
    return (got.basis, got.start, got.end, got.precision) == (
        expected.basis,
        expected.start,
        expected.end,
        expected.precision,
    )


@pytest.mark.parametrize("day", DAYS)
@pytest.mark.parametrize("form", FORMS)
def test_a_stated_date_means_what_the_resolver_says_it_means(day: date, form: DateForm) -> None:
    _, expected = times.stated(day, form)
    assert _agrees(expected, None)


@pytest.mark.parametrize("day", DAYS)
def test_a_time_of_day_after_a_day_is_dropped(day: date) -> None:
    words, expected = times.stated(day, "iso", "08:15")
    assert words.endswith(" 08:15")
    assert expected.precision == "day"
    assert _agrees(expected, None)


@pytest.mark.parametrize("year", [1999, 2019, 2024])
def test_since_a_year_has_a_start_and_no_end(year: int) -> None:
    _, expected = times.since(year)
    assert expected.end is None
    assert _agrees(expected, None)


UNITS = [
    ("day", 1, True),
    ("day", 3, False),
    ("week", 1, True),
    ("week", 2, True),
    ("week", 4, False),
    ("month", 1, True),
    ("month", 3, False),
    ("month", 14, False),
    ("year", 1, True),
    ("year", 2, False),
]


@pytest.mark.parametrize("anchor_day", DAYS)
@pytest.mark.parametrize(("unit", "count", "spelled"), UNITS)
def test_a_relative_time_means_what_the_resolver_says_against_a_day_anchor(
    anchor_day: date, unit: str, count: int, spelled: bool
) -> None:
    anchor = DocDate(anchor_day, "day")
    _, expected = times.relative(unit, count, anchor, spelled=spelled)  # type: ignore[arg-type]
    assert expected.basis == "relative_to_document_date"
    assert _agrees(expected, Anchor(anchor_day, "day"))


@pytest.mark.parametrize("anchor_day", DAYS)
@pytest.mark.parametrize(("unit", "count", "spelled"), UNITS)
def test_what_a_coarse_or_missing_anchor_cannot_place_is_unresolved_in_the_key_too(
    anchor_day: date, unit: str, count: int, spelled: bool
) -> None:
    month_only = DocDate(anchor_day.replace(day=1), "month")
    for anchor in (month_only, None):
        _, expected = times.relative(unit, count, anchor, spelled=spelled)  # type: ignore[arg-type]
        resolver_anchor = Anchor(anchor.start, anchor.precision) if anchor else None
        assert _agrees(expected, resolver_anchor)


def test_a_week_ago_is_a_monday_to_sunday_week() -> None:
    _, expected = times.relative("week", 2, DocDate(date(2024, 3, 18), "day"), spelled=False)
    assert (expected.start, expected.end) == (date(2024, 3, 4), date(2024, 3, 10))


def test_the_words_for_one_are_the_short_forms() -> None:
    anchor = DocDate(date(2024, 3, 18), "day")
    assert times.relative("day", 1, anchor, spelled=True)[0] == "yesterday"
    assert times.relative("week", 1, anchor, spelled=True)[0] == "last week"
    assert times.relative("month", 1, anchor, spelled=True)[0] == "last month"
    assert times.relative("year", 1, anchor, spelled=True)[0] == "last year"
    assert times.relative("week", 1, anchor, spelled=False)[0] == "1 week ago"


def test_on_admission_is_stated_and_unplaceable() -> None:
    expected = times.unplaceable("on admission")
    assert expected.basis == "unresolved"
    assert resolve("on admission", None).basis == "unresolved"


def test_a_document_date_text_matches_its_precision() -> None:
    assert DocDate(date(2024, 3, 18), "day").text() == "2024-03-18"
    assert DocDate(date(2024, 3, 1), "month").text() == "2024-03"
    assert DocDate(date(2024, 1, 1), "year").text() == "2024"
