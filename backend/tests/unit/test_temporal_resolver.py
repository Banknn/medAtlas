"""The temporal resolver: absolute and relative expressions, and everything it must leave alone.

The rules under test (ADR-0017): unknown stays unknown; a relative expression is resolved only
against an explicit anchor that is fine enough for its unit; the result never claims more precision
than the words; and nothing is guessed.
"""

import calendar
from datetime import date
from pathlib import Path

import pytest

from medatlas.extraction.service import temporal_resolver
from medatlas.extraction.service.temporal_resolver import resolve
from medatlas.extraction.type.temporal import RESOLVER_VERSION, Anchor, Resolution

# 2024-03-18 is a Monday.
DAY = Anchor(date(2024, 3, 18), "day")
MONTH = Anchor(date(2024, 3, 1), "month")
YEAR = Anchor(date(2024, 1, 1), "year")


def stated(
    start: date | None, end: date | None, precision: str, *, hedged: bool = False
) -> Resolution:
    return Resolution("stated_date", start, end, precision, hedged=hedged)  # type: ignore[arg-type]


def relative(
    anchor: Anchor, start: date, end: date, precision: str, *, hedged: bool = False
) -> Resolution:
    return Resolution(
        "relative_to_document_date",
        start,
        end,
        precision,  # type: ignore[arg-type]
        anchor=anchor,
        hedged=hedged,
    )


UNRESOLVED = Resolution("unresolved")


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("2024-03-04", stated(date(2024, 3, 4), date(2024, 3, 4), "day")),
        ("2024-03-04 08:15", stated(date(2024, 3, 4), date(2024, 3, 4), "day")),
        ("2024-03-04T08:15:30", stated(date(2024, 3, 4), date(2024, 3, 4), "day")),
        ("2024-03", stated(date(2024, 3, 1), date(2024, 3, 31), "month")),
        ("2024-02", stated(date(2024, 2, 1), date(2024, 2, 29), "month")),
        ("2023-02", stated(date(2023, 2, 1), date(2023, 2, 28), "month")),
        ("2024", stated(date(2024, 1, 1), date(2024, 12, 31), "year")),
        ("in 1989", stated(date(1989, 1, 1), date(1989, 12, 31), "year")),
        ("on 4 March 2024", stated(date(2024, 3, 4), date(2024, 3, 4), "day")),
        ("4th march 2024", stated(date(2024, 3, 4), date(2024, 3, 4), "day")),
        ("4 Mar 2024", stated(date(2024, 3, 4), date(2024, 3, 4), "day")),
        ("March 4, 2024", stated(date(2024, 3, 4), date(2024, 3, 4), "day")),
        ("Mar 4 2024 08:15", stated(date(2024, 3, 4), date(2024, 3, 4), "day")),
        ("Sept. 2024", stated(date(2024, 9, 1), date(2024, 9, 30), "month")),
        ("March 2024", stated(date(2024, 3, 1), date(2024, 3, 31), "month")),
        ("in March, 2024", stated(date(2024, 3, 1), date(2024, 3, 31), "month")),
        ("as of 2024-03-04", stated(date(2024, 3, 4), date(2024, 3, 4), "day")),
        ("dated 2024-03-04", stated(date(2024, 3, 4), date(2024, 3, 4), "day")),
        ("  2024-03-04.  ", stated(date(2024, 3, 4), date(2024, 3, 4), "day")),
        (
            "\uff12\uff10\uff12\uff14-\uff10\uff13-\uff10\uff14",
            stated(date(2024, 3, 4), date(2024, 3, 4), "day"),
        ),  # full-width digits
        ("about 2019", stated(date(2019, 1, 1), date(2019, 12, 31), "year", hedged=True)),
    ],
)
def test_an_absolute_date_resolves_without_an_anchor(expression: str, expected: Resolution) -> None:
    assert resolve(expression, None) == expected


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("since 2019", stated(date(2019, 1, 1), None, "year")),
        ("since March 2024", stated(date(2024, 3, 1), None, "month")),
        ("since 2024-03-04", stated(date(2024, 3, 4), None, "day")),
        ("Since 4 March 2024", stated(date(2024, 3, 4), None, "day")),
    ],
)
def test_since_gives_a_start_and_no_end(expression: str, expected: Resolution) -> None:
    assert resolve(expression, None) == expected


def test_an_absolute_date_does_not_use_the_anchor() -> None:
    result = resolve("2024-03-04", DAY)
    assert result.basis == "stated_date"
    assert result.anchor is None


@pytest.mark.parametrize(
    "expression",
    [
        "",
        "   ",
        ".",
        "03/04/2024",  # day-first or month-first: ambiguous, so not guessed
        "2024/03/04",
        "03-04-2024",
        "2024-3-4",
        "last spring",  # a season depends on the hemisphere
        "summer 2023",
        "after the surgery",  # another event is the reference
        "at discharge",
        "for two weeks",  # a duration, not a time
        "for the past 2 weeks",
        "2024-02-30",  # not a real date
        "2024-13-01",
        "2024-00",
        "1700",  # outside the years this resolver reads
        "2400",
        "since last year",
        "in yesterday",
        "tomorrow",
        "next week",
        "0 days ago",
        "two fortnights ago",
        "1000 days ago",
        "999 years ago",
        "yesterday afternoon",
        "from 2019",
        "๒๐๒๔",  # Thai digits: another script is not read
        "4 มีนาคม 2567",
        "2024-03-04 and 2024-03-18",
        "march",
    ],
)
def test_what_is_not_understood_is_unresolved_even_with_an_anchor(expression: str) -> None:
    assert resolve(expression, None) == UNRESOLVED
    assert resolve(expression, DAY) == UNRESOLVED


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("today", relative(DAY, date(2024, 3, 18), date(2024, 3, 18), "day")),
        ("yesterday", relative(DAY, date(2024, 3, 17), date(2024, 3, 17), "day")),
        ("3 days ago", relative(DAY, date(2024, 3, 15), date(2024, 3, 15), "day")),
        ("three days ago", relative(DAY, date(2024, 3, 15), date(2024, 3, 15), "day")),
        ("a day ago", relative(DAY, date(2024, 3, 17), date(2024, 3, 17), "day")),
        # A week is the Monday-to-Sunday week that contains the shifted date, not a single day.
        ("2 weeks ago", relative(DAY, date(2024, 3, 4), date(2024, 3, 10), "day")),
        ("a week ago", relative(DAY, date(2024, 3, 11), date(2024, 3, 17), "day")),
        ("last week", relative(DAY, date(2024, 3, 11), date(2024, 3, 17), "day")),
        ("last month", relative(DAY, date(2024, 2, 1), date(2024, 2, 29), "month")),
        ("3 months ago", relative(DAY, date(2023, 12, 1), date(2023, 12, 31), "month")),
        ("last year", relative(DAY, date(2023, 1, 1), date(2023, 12, 31), "year")),
        ("5 years ago", relative(DAY, date(2019, 1, 1), date(2019, 12, 31), "year")),
        (
            "About two weeks ago",
            relative(DAY, date(2024, 3, 4), date(2024, 3, 10), "day", hedged=True),
        ),
    ],
)
def test_a_relative_expression_resolves_against_a_day_anchor(
    expression: str, expected: Resolution
) -> None:
    assert resolve(expression, DAY) == expected


def test_a_week_that_spans_a_new_year_is_kept_whole() -> None:
    wednesday = Anchor(date(2024, 1, 3), "day")
    assert resolve("last week", wednesday) == relative(
        wednesday, date(2023, 12, 25), date(2023, 12, 31), "day"
    )


def test_months_are_counted_by_calendar_month_not_by_days() -> None:
    end_of_month = Anchor(date(2024, 3, 31), "day")
    assert resolve("1 month ago", end_of_month) == relative(
        end_of_month, date(2024, 2, 1), date(2024, 2, 29), "month"
    )
    january = Anchor(date(2024, 1, 15), "day")
    assert resolve("last month", january) == relative(
        january, date(2023, 12, 1), date(2023, 12, 31), "month"
    )


@pytest.mark.parametrize("expression", ["today", "yesterday", "3 days ago", "2 weeks ago"])
def test_a_month_precision_anchor_cannot_place_a_day_or_a_week(expression: str) -> None:
    assert resolve(expression, MONTH) == UNRESOLVED


def test_a_month_precision_anchor_can_place_months_and_years() -> None:
    assert resolve("last month", MONTH) == relative(
        MONTH, date(2024, 2, 1), date(2024, 2, 29), "month"
    )
    assert resolve("last year", MONTH) == relative(
        MONTH, date(2023, 1, 1), date(2023, 12, 31), "year"
    )


@pytest.mark.parametrize(
    "expression", ["today", "yesterday", "3 days ago", "2 weeks ago", "last month", "3 months ago"]
)
def test_a_year_precision_anchor_places_nothing_finer_than_a_year(expression: str) -> None:
    assert resolve(expression, YEAR) == UNRESOLVED


def test_a_year_precision_anchor_can_place_years() -> None:
    assert resolve("last year", YEAR) == relative(
        YEAR, date(2023, 1, 1), date(2023, 12, 31), "year"
    )
    assert resolve("2 years ago", YEAR) == relative(
        YEAR, date(2022, 1, 1), date(2022, 12, 31), "year"
    )


@pytest.mark.parametrize(
    "expression",
    ["today", "yesterday", "3 days ago", "2 weeks ago", "last week", "last month", "last year"],
)
def test_without_an_anchor_a_relative_expression_stays_unresolved(expression: str) -> None:
    """Never the upload date, never the current date: no anchor means no resolution."""
    assert resolve(expression, None) == UNRESOLVED


def test_the_resolver_has_no_clock() -> None:
    source = Path(temporal_resolver.__file__).read_text(encoding="utf-8")
    for forbidden in ("now(", ".today(", "datetime.", "time.time", "utcnow"):
        assert forbidden not in source, forbidden


CORPUS = [
    "2024-03-04",
    "2024-03",
    "2024",
    "since 2019",
    "since March 2024",
    "March 4, 2024",
    "today",
    "yesterday",
    "2 weeks ago",
    "last week",
    "last month",
    "3 months ago",
    "last year",
    "5 years ago",
    "03/04/2024",
    "last spring",
    "after the surgery",
    "",
]


@pytest.mark.parametrize("anchor", [None, DAY, MONTH, YEAR])
@pytest.mark.parametrize("expression", CORPUS)
def test_every_result_has_a_consistent_shape(expression: str, anchor: Anchor | None) -> None:
    r = resolve(expression, anchor)
    assert r.basis in {"stated_date", "relative_to_document_date", "unresolved"}
    if r.basis == "unresolved":
        assert (r.start, r.end, r.precision, r.anchor) == (None, None, None, None)
        return
    assert r.precision is not None
    assert r.start is not None or r.end is not None
    if r.start and r.end:
        assert r.start <= r.end
    if r.basis == "stated_date":
        assert r.anchor is None
    else:
        assert r.anchor == anchor  # it names the anchor it used, and only a given one
    if r.precision in {"month", "year"}:
        if r.start:
            assert r.start.day == 1
            assert r.precision == "month" or r.start.month == 1
        if r.end:
            assert r.end.day == calendar.monthrange(r.end.year, r.end.month)[1]
            assert r.precision == "month" or (r.end.month, r.end.day) == (12, 31)


def test_the_version_is_recorded_so_a_change_is_visible() -> None:
    assert RESOLVER_VERSION == "1"


def test_the_precision_vocabulary_is_the_one_subjects_use() -> None:
    """`extraction` may not import `subject`, so it names the precisions itself; they must agree."""
    from typing import get_args

    from medatlas.extraction.type.temporal import Precision as ExtractionPrecision
    from medatlas.subject.type.partial_date import Precision as SubjectPrecision

    assert get_args(ExtractionPrecision) == get_args(SubjectPrecision)
