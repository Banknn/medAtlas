"""Writing a date the way a document would, and what that writing means.

Each function returns the words and the `ExpectedTime` a careful reader would give for them. The
meaning is worked out here from the calendar, **not** by calling the pipeline's resolver, so that
the answer key and the resolver are two independent statements that the key reader then compares
(docs/EVALUATION.md: a key cannot disagree with the code it scores). The forms used are the ones
the resolver documents; anything else would be an `unresolved` time, which is also written here on
purpose (`unplaceable`).
"""

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from medatlas.extraction.type.golden import ExpectedTime

Precision = Literal["year", "month", "day"]
DateForm = Literal["iso", "day_month_year", "month_day_year", "month_year", "year"]

MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
_NUMBER_WORDS = (
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
)


@dataclass(frozen=True)
class DocDate:
    """The date a person records for a document: the first day of a period, and how fine it is."""

    start: date
    precision: Precision

    def text(self) -> str:
        if self.precision == "day":
            return self.start.isoformat()
        if self.precision == "month":
            return self.start.strftime("%Y-%m")
        return self.start.strftime("%Y")


def stated(day: date, form: DateForm, clock: str | None = None) -> tuple[str, ExpectedTime]:
    """`day` written in `form`, and the time that wording states (a day, a month, or a year).

    `clock` ("08:15") may follow a day; the resolver drops it, because precision stops at the day.
    """
    if form == "iso":
        words = day.isoformat()
    elif form == "day_month_year":
        words = f"{day.day} {MONTHS[day.month - 1]} {day.year}"
    elif form == "month_day_year":
        words = f"{MONTHS[day.month - 1]} {day.day}, {day.year}"
    elif form == "month_year":
        words = f"{MONTHS[day.month - 1]} {day.year}"
    else:
        words = str(day.year)
    if form == "month_year":
        last = calendar.monthrange(day.year, day.month)[1]
        return words, ExpectedTime(
            basis="stated_date",
            expression=words,
            start=day.replace(day=1),
            end=day.replace(day=last),
            precision="month",
        )
    if form == "year":
        return words, ExpectedTime(
            basis="stated_date",
            expression=words,
            start=date(day.year, 1, 1),
            end=date(day.year, 12, 31),
            precision="year",
        )
    if clock is not None:
        words = f"{words} {clock}"
    return words, ExpectedTime(
        basis="stated_date", expression=words, start=day, end=day, precision="day"
    )


def since(year: int) -> tuple[str, ExpectedTime]:
    """ "since 2019": a start and no end, because the document does not say it ended."""
    words = f"since {year}"
    return words, ExpectedTime(
        basis="stated_date", expression=words, start=date(year, 1, 1), precision="year"
    )


def unplaceable(words: str) -> ExpectedTime:
    """Words that state a time the resolver cannot place ("on admission"): honestly unresolved."""
    return ExpectedTime(basis="unresolved", expression=words)


def not_stated() -> ExpectedTime:
    return ExpectedTime(basis="not_stated")


def _count(count: int, *, spelled: bool) -> str:
    return _NUMBER_WORDS[count] if spelled and count < len(_NUMBER_WORDS) else str(count)


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def relative(
    unit: Literal["day", "week", "month", "year"],
    count: int,
    anchor: DocDate | None,
    *,
    spelled: bool,
) -> tuple[str, ExpectedTime]:
    """ "N <unit>s ago", resolved against the recorded document date, as the resolver documents it.

    A unit finer than the anchor (days or weeks against a month-only date) or any unit with no
    anchor at all is unresolved: the document says a time, and the words cannot be placed.
    """
    if unit == "year" and count == 1 and spelled:
        words = "last year"
    elif unit == "month" and count == 1 and spelled:
        words = "last month"
    elif unit == "week" and count == 1 and spelled:
        words = "last week"
    elif unit == "day" and count == 1 and spelled:
        words = "yesterday"
    else:
        plural = "" if count == 1 else "s"
        words = f"{_count(count, spelled=spelled)} {unit}{plural} ago"

    has_day = anchor is not None and anchor.precision == "day"
    has_month = anchor is not None and anchor.precision in {"month", "day"}
    if (
        anchor is None
        or (unit in {"day", "week"} and not has_day)
        or (unit == "month" and not has_month)
    ):
        return words, unplaceable(words)

    today = anchor.start
    if unit == "day":
        target = today - timedelta(days=count)
        return words, _relative_time(words, target, target, "day")
    if unit == "week":
        monday = _monday(today - timedelta(days=7 * count))
        return words, _relative_time(words, monday, monday + timedelta(days=6), "day")
    if unit == "month":
        index = today.year * 12 + (today.month - 1) - count
        year, month = index // 12, index % 12 + 1
        first = date(year, month, 1)
        last = date(year, month, calendar.monthrange(year, month)[1])
        return words, _relative_time(words, first, last, "month")
    year = today.year - count
    return words, _relative_time(words, date(year, 1, 1), date(year, 12, 31), "year")


def _relative_time(words: str, start: date, end: date, precision: Precision) -> ExpectedTime:
    return ExpectedTime(
        basis="relative_to_document_date",
        expression=words,
        start=start,
        end=end,
        precision=precision,
    )
