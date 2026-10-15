"""Resolving a time expression to dates, deterministically (ADR-0017, docs/EXTRACTION.md section 7).

The model quotes the words a document uses for a time ("2024-03-04", "since 2019", "two weeks ago").
This module, not the model, turns them into dates. It is pure: it has no clock, no database, and no
default. What it does not understand it returns as `unresolved` with nothing guessed, and a relative
expression is resolved only against an explicit anchor (the recorded document date) that is at least
as fine as the expression's unit.

Accepted (after lowercasing, collapsing whitespace, and dropping trailing punctuation), with an
optional leading "about", "approximately", "around", or "roughly" that marks the result hedged:

* absolute, with an optional leading "on", "in", "as of", or "dated": ``YYYY-MM-DD``, ``YYYY-MM``,
  ``YYYY``, ``D Month YYYY``, ``Month D, YYYY``, ``Month YYYY``. An ISO or word date may be followed
  by a time of day (``08:15``), which is dropped: precision stops at the day.
* open-ended, with a leading "since" and one absolute form: a start and no end.
* relative, only with an anchor: ``today``, ``yesterday``, ``N days ago``, ``N weeks ago``,
  ``last week``, ``last month``, ``last year``, ``N months ago``, ``N years ago`` (N is digits or a
  word from one to twenty; "a" and "an" mean one). Each resolves to the calendar unit that contains
  the shifted date, so it never claims more than it says: a day, a Monday-to-Sunday week, a month,
  or a year.

Everything else is unresolved: ``03/04/2024`` (ambiguous), a season, another event as the reference
("after the surgery"), a duration ("for two weeks"), an impossible date, text in another language,
and a relative expression with no anchor or an anchor too coarse for its unit.
"""

import calendar
import re
import unicodedata
from datetime import date, timedelta

from medatlas.extraction.type.temporal import UNRESOLVED, Anchor, Precision, Resolution

_MIN_YEAR = 1800
_MAX_YEAR = 2199

_MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "sept": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}

_NUMBER_WORDS = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
}

# ASCII only: `\d` would accept digits of other scripts, which this resolver does not understand.
_MONTH_NAME = "|".join(sorted(_MONTHS, key=len, reverse=True))
_TIME_OF_DAY = r"(?:[ t][0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?)?"

_FRAME = re.compile(
    r"(?:(?P<qualifier>about|approximately|around|roughly) )?"
    r"(?:(?P<prefix>on|in|as of|dated|since) )?(?P<body>.+)",
    re.ASCII,
)
_ISO_DAY = re.compile(rf"([0-9]{{4}})-([0-9]{{2}})-([0-9]{{2}}){_TIME_OF_DAY}", re.ASCII)
_ISO_MONTH = re.compile(r"([0-9]{4})-([0-9]{2})", re.ASCII)
_YEAR = re.compile(r"([0-9]{4})", re.ASCII)
_DAY_MONTH_YEAR = re.compile(
    rf"([0-9]{{1,2}})(?:st|nd|rd|th)? ({_MONTH_NAME})\.?,? ([0-9]{{4}}){_TIME_OF_DAY}", re.ASCII
)
_MONTH_DAY_YEAR = re.compile(
    rf"({_MONTH_NAME})\.? ([0-9]{{1,2}})(?:st|nd|rd|th)?,? ([0-9]{{4}}){_TIME_OF_DAY}", re.ASCII
)
_MONTH_YEAR = re.compile(rf"({_MONTH_NAME})\.?,? ([0-9]{{4}})", re.ASCII)
_AGO = re.compile(
    r"([0-9]{1,3}|[a-z]+) (day|days|week|weeks|month|months|year|years) ago", re.ASCII
)
_LAST = re.compile(r"last (week|month|year)", re.ASCII)

_Span = tuple[date, date, Precision]


def resolve(expression: str, anchor: Anchor | None) -> Resolution:
    """Resolve the words of a time expression. Never raises; what it cannot place is unresolved."""
    text = _normalise(expression)
    if not text:
        return UNRESOLVED
    frame = _FRAME.fullmatch(text)
    if frame is None:  # cannot happen for a non-empty text; kept so a bug fails safe
        return UNRESOLVED
    hedged = frame["qualifier"] is not None
    prefix, body = frame["prefix"], frame["body"]

    absolute = _absolute(body)
    if prefix == "since":
        if absolute is None:
            return UNRESOLVED
        start, _, precision = absolute
        return Resolution("stated_date", start=start, precision=precision, hedged=hedged)
    if absolute is not None:
        start, end, precision = absolute
        return Resolution("stated_date", start, end, precision, hedged=hedged)
    if prefix is not None:  # a leading word is only meaningful before an absolute date
        return UNRESOLVED

    relative = _relative(body, anchor)
    if relative is None or anchor is None:
        return UNRESOLVED
    start, end, precision = relative
    return Resolution(
        "relative_to_document_date", start, end, precision, anchor=anchor, hedged=hedged
    )


def _normalise(expression: str) -> str:
    text = unicodedata.normalize("NFKC", expression).casefold()
    text = " ".join(text.split())
    return text.rstrip(" .,;:")


# --- absolute ----------------------------------------------------------------------------------


def _absolute(body: str) -> _Span | None:
    try:
        return _absolute_unchecked(body)
    except ValueError:  # an impossible date, such as 2024-02-30
        return None


def _absolute_unchecked(body: str) -> _Span | None:
    if match := _ISO_DAY.fullmatch(body):
        return _day(int(match[1]), int(match[2]), int(match[3]))
    if match := _ISO_MONTH.fullmatch(body):
        return _month(int(match[1]), int(match[2]))
    if match := _YEAR.fullmatch(body):
        return _year(int(match[1]))
    if match := _DAY_MONTH_YEAR.fullmatch(body):
        return _day(int(match[3]), _MONTHS[match[2]], int(match[1]))
    if match := _MONTH_DAY_YEAR.fullmatch(body):
        return _day(int(match[3]), _MONTHS[match[1]], int(match[2]))
    if match := _MONTH_YEAR.fullmatch(body):
        return _month(int(match[2]), _MONTHS[match[1]])
    return None


def _check_year(year: int) -> None:
    if not _MIN_YEAR <= year <= _MAX_YEAR:
        raise ValueError("a year outside the range this resolver reads")


def _day(year: int, month: int, day: int) -> _Span:
    _check_year(year)
    found = date(year, month, day)
    return found, found, "day"


def _month(year: int, month: int) -> _Span:
    _check_year(year)
    first = date(year, month, 1)
    return first, date(year, month, calendar.monthrange(year, month)[1]), "month"


def _year(year: int) -> _Span:
    _check_year(year)
    return date(year, 1, 1), date(year, 12, 31), "year"


# --- relative ----------------------------------------------------------------------------------

_DAY_LEVEL = ("day",)
_MONTH_LEVEL = ("month", "day")


def _relative(body: str, anchor: Anchor | None) -> _Span | None:
    """The period a relative expression names, or None if it is not understood or placed."""
    if anchor is None:
        return None
    try:
        return _relative_unchecked(body, anchor)
    except (ValueError, OverflowError):  # a shift that leaves the calendar
        return None


def _relative_unchecked(body: str, anchor: Anchor) -> _Span | None:
    today = anchor.start
    has_day = anchor.precision in _DAY_LEVEL
    has_month = anchor.precision in _MONTH_LEVEL

    if body == "today":
        return (today, today, "day") if has_day else None
    if body == "yesterday":
        return _one_day(today - timedelta(days=1)) if has_day else None
    if match := _LAST.fullmatch(body):
        unit, count = match[1], 1
    elif match := _AGO.fullmatch(body):
        number = _number(match[1])
        if number is None or number < 1:
            return None
        unit, count = match[2].rstrip("s"), number
    else:
        return None

    if unit == "day":
        return _one_day(today - timedelta(days=count)) if has_day else None
    if unit == "week":
        return _week(today - timedelta(days=7 * count)) if has_day else None
    if unit == "month":
        return _month_before(today, count) if has_month else None
    return _year(today.year - count)  # a year-precision anchor is enough


def _number(word: str) -> int | None:
    return int(word) if word.isascii() and word.isdigit() else _NUMBER_WORDS.get(word)


def _one_day(day: date) -> _Span:
    return day, day, "day"


def _week(day: date) -> _Span:
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=6), "day"


def _month_before(day: date, months: int) -> _Span:
    index = day.year * 12 + (day.month - 1) - months
    return _month(index // 12, index % 12 + 1)
