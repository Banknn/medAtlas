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
    purpose: str = "research",
) -> Subject:
    """Create a synthetic subject. Subjects are never created any other way."""
    with db.transaction() as conn:
        return create_subject_in(
            conn,
            display_label=display_label,
            recorded_sex=recorded_sex,
            birth_date_text=birth_date_text,
            birth_date_precision=birth_date_precision,
            synthetic_batch_id=synthetic_batch_id,
            purpose=purpose,
        )


def create_subject_in(
    conn: Connection,
    *,
    display_label: str,
    recorded_sex: str | None = None,
    birth_date_text: str | None = None,
    birth_date_precision: Precision | None = None,
    synthetic_batch_id: UUID | None = None,
    purpose: str = "research",
) -> Subject:
    """The same, inside a transaction another module's service opened (the generator makes a
    subject and its documents in one)."""
    if (birth_date_text is None) != (birth_date_precision is None):
        raise AppError(
            "invalid_birth_date", "Birth date needs a value and a precision", status_code=422
        )
    birth_date = _parse_birth_date(birth_date_text, birth_date_precision)
    return subject_repo.insert(
        conn,
        display_label=display_label,
        recorded_sex=recorded_sex,
        birth_date=birth_date,
        synthetic_batch_id=synthetic_batch_id,
        purpose=purpose,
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


def list_subjects(
    db: Database,
    limit: int,
    cursor: str | None,
    *,
    purpose: str = "research",
    synthetic_batch_id: UUID | None = None,
) -> Page[Subject]:
    """A page of subjects. Research subjects only unless asked (ADR-0023, D2); naming a batch
    lists that batch's subjects whatever their purpose."""
    after = decode_cursor(cursor) if cursor else None
    if synthetic_batch_id is not None:
        purpose = "all"
    with db.transaction() as conn:
        rows = subject_repo.list_page(
            conn, limit, after, purpose=purpose, synthetic_batch_id=synthetic_batch_id
        )
    return build_page(rows, limit, lambda s: PageCursor(created_at=s.created_at, id=s.id))


def ensure_exists(conn: Connection, subject_id: UUID) -> Subject:
    """For another module's workflow that refers to a subject by id in a request body."""
    subject = subject_repo.get(conn, subject_id)
    if subject is None:
        raise AppError("subject_not_found", "Subject not found", status_code=422)
    return subject


def ensure_assignable(
    conn: Connection, subject_id: UUID, *, synthetic_batch_id: UUID | None
) -> Subject:
    """A subject a document may be attached to by a person or an upload.

    An evaluation subject belongs to the batch that made it: only a document of that batch may be
    attached to it, so the answer key of the batch stays true of what is stored (ADR-0023, D2).
    """
    subject = ensure_exists(conn, subject_id)
    if subject.purpose == "evaluation" and subject.synthetic_batch_id != synthetic_batch_id:
        raise AppError(
            "evaluation_subject",
            "Documents are attached to an evaluation subject only by the generator that made it",
            status_code=409,
        )
    return subject


def labels_for_batch(conn: Connection, synthetic_batch_id: UUID) -> dict[str, UUID]:
    """The subjects a batch has made so far, by display label (a stopped load resumes from this)."""
    return subject_repo.labels_for_batch(conn, synthetic_batch_id)


def exists_in_batch(conn: Connection, synthetic_batch_id: UUID, display_label: str) -> bool:
    return subject_repo.exists_in_batch(conn, synthetic_batch_id, display_label)


def display_labels(conn: Connection, subject_ids: Sequence[UUID]) -> dict[UUID, str]:
    """Labels for showing a subject next to another module's records, in one query."""
    if not subject_ids:
        return {}
    return subject_repo.display_labels(conn, subject_ids)
