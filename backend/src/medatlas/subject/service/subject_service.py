"""Subject workflows: create, read, list, and the checks other modules rely on.

Functions that take a `Database` open their own transaction. Functions that take a `Connection`
are meant to be called inside a transaction opened by another module's service (a workflow that
spans modules runs in one transaction, docs/ARCHITECTURE.md section 3.3).
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from medatlas.platform.pagination import Page, PageCursor, build_page, decode_cursor
from medatlas.subject.repo import subject_repo
from medatlas.subject.type.partial_date import PartialDate, Precision
from medatlas.subject.type.subject import Subject


def create_subject(
    db: Database,
    *,
    display_label: str,
    recorded_sex: str | None = None,
    birth_date_text: str | None = None,
    birth_date_precision: Precision | None = None,
    synthetic_batch_id: UUID | None = None,
) -> Subject:
    """Create a synthetic subject. Subjects are never created any other way."""
    if (birth_date_text is None) != (birth_date_precision is None):
        raise AppError(
            "invalid_birth_date", "Birth date needs a value and a precision", status_code=422
        )
    birth_date = _parse_birth_date(birth_date_text, birth_date_precision)
    with db.transaction() as conn:
        return subject_repo.insert(
            conn,
            display_label=display_label,
            recorded_sex=recorded_sex,
            birth_date=birth_date,
            synthetic_batch_id=synthetic_batch_id,
        )


def _parse_birth_date(text: str | None, precision: Precision | None) -> PartialDate | None:
    if text is None or precision is None:
        return None
    try:
        birth_date = PartialDate.parse(text, precision)
    except ValueError as error:
        raise AppError(
            "invalid_birth_date", "Birth date is not a valid date", status_code=422
        ) from error
    if birth_date.start > datetime.now(UTC).date():
        raise AppError("invalid_birth_date", "Birth date cannot be in the future", status_code=422)
    return birth_date


def get_subject(db: Database, subject_id: UUID) -> Subject:
    with db.transaction() as conn:
        subject = subject_repo.get(conn, subject_id)
    if subject is None:
        raise AppError("subject_not_found", "Subject not found", status_code=404)
    return subject


def list_subjects(db: Database, limit: int, cursor: str | None) -> Page[Subject]:
    after = decode_cursor(cursor) if cursor else None
    with db.transaction() as conn:
        rows = subject_repo.list_page(conn, limit, after)
    return build_page(rows, limit, lambda s: PageCursor(created_at=s.created_at, id=s.id))


def ensure_exists(conn: Connection, subject_id: UUID) -> Subject:
    """For another module's workflow that refers to a subject by id in a request body."""
    subject = subject_repo.get(conn, subject_id)
    if subject is None:
        raise AppError("subject_not_found", "Subject not found", status_code=422)
    return subject


def display_labels(conn: Connection, subject_ids: Sequence[UUID]) -> dict[UUID, str]:
    """Labels for showing a subject next to another module's records, in one query."""
    if not subject_ids:
        return {}
    return subject_repo.display_labels(conn, subject_ids)
