"""The document date a person records when they upload a version (ADR-0017).

It is optional, recorded with a precision, and "as recorded": nothing verifies it, and nothing
fills it in. It is the only anchor for resolving a phrase such as "two weeks ago", so it is never
taken from the upload time, the current date, or the text of the document.
"""

from datetime import UTC, datetime

from medatlas.platform.errors import AppError
from medatlas.subject.type.partial_date import PartialDate, Precision


def parse_document_date(text: str | None, precision: Precision | None) -> PartialDate | None:
    """The date, or None if none was recorded. A value and a precision go together."""
    text = (text or "").strip() or None
    if (text is None) != (precision is None):
        raise AppError(
            "invalid_document_date",
            "A document date needs both a value and a precision",
            status_code=422,
        )
    if text is None or precision is None:
        return None
    try:
        parsed = PartialDate.parse(text, precision)
    except ValueError:
        raise AppError(
            "invalid_document_date", "The document date is not a valid date", status_code=422
        ) from None
    if parsed.start > datetime.now(UTC).date():
        raise AppError(
            "invalid_document_date", "The document date cannot be in the future", status_code=422
        )
    return parsed
