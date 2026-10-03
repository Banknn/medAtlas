from datetime import date

import pytest

from medatlas.subject.type.partial_date import PartialDate


@pytest.mark.parametrize(
    ("text", "precision", "start"),
    [
        ("1984", "year", date(1984, 1, 1)),
        ("1984-03", "month", date(1984, 3, 1)),
        ("1984-03-15", "day", date(1984, 3, 15)),
    ],
)
def test_a_date_is_stored_as_the_start_of_its_period_and_round_trips(
    text: str, precision: str, start: date
) -> None:
    parsed = PartialDate.parse(text, precision)  # type: ignore[arg-type]
    assert parsed.start == start
    assert parsed.precision == precision
    assert parsed.to_text() == text


@pytest.mark.parametrize(
    ("text", "precision"),
    [
        ("1984-03", "year"),  # more detail than the stated precision
        ("1984", "month"),  # less detail than the stated precision
        ("1984-3", "month"),
        ("84", "year"),
        ("1984-13", "month"),
        ("1984-02-30", "day"),
        ("0000", "year"),
        ("١٩٨٤", "year"),  # non-ASCII digits
        ("1984-03-15T00:00", "day"),
        ("", "year"),
    ],
)
def test_a_value_that_does_not_match_its_precision_is_rejected(text: str, precision: str) -> None:
    with pytest.raises(ValueError):  # noqa: PT011  (the message is not part of the contract)
        PartialDate.parse(text, precision)  # type: ignore[arg-type]
