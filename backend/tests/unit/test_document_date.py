"""Reading the document date a person records at upload (ADR-0017)."""

from datetime import UTC, date, datetime, timedelta

import pytest

from medatlas.document.service.document_date import parse_document_date
from medatlas.platform.errors import AppError
from medatlas.subject.type.partial_date import PartialDate


def test_no_date_is_none() -> None:
    assert parse_document_date(None, None) is None
    assert parse_document_date("", None) is None
    assert parse_document_date("   ", None) is None


@pytest.mark.parametrize(
    ("text", "precision", "expected"),
    [
        ("2024", "year", PartialDate(date(2024, 1, 1), "year")),
        ("2024-03", "month", PartialDate(date(2024, 3, 1), "month")),
        ("2024-03-04", "day", PartialDate(date(2024, 3, 4), "day")),
        (" 2024-03-04 ", "day", PartialDate(date(2024, 3, 4), "day")),
    ],
)
def test_a_date_is_read_to_its_precision(text: str, precision: str, expected: PartialDate) -> None:
    assert parse_document_date(text, precision) == expected  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("text", "precision"),
    [
        ("2024-03-04", None),  # a value without a precision
        (None, "day"),  # a precision without a value
        ("", "day"),
        ("2024-03", "day"),  # the value does not fit the precision
        ("2024-03-04", "year"),
        ("2024-02-30", "day"),  # not a real date
        ("03/04/2024", "day"),
        ("not a date", "day"),
    ],
)
def test_a_value_and_precision_that_do_not_agree_are_refused(
    text: str | None, precision: str | None
) -> None:
    with pytest.raises(AppError) as error:
        parse_document_date(text, precision)  # type: ignore[arg-type]
    assert error.value.code == "invalid_document_date"
    assert error.value.status_code == 422


def test_a_date_in_the_future_is_refused() -> None:
    tomorrow = (datetime.now(UTC) + timedelta(days=2)).date().isoformat()
    with pytest.raises(AppError) as error:
        parse_document_date(tomorrow, "day")
    assert error.value.code == "invalid_document_date"
