"""SQL for the subject table. Persistence only: no decisions about what the results mean."""

from collections.abc import Sequence
from datetime import date
from typing import Any
from uuid import UUID

from medatlas.platform.db import Connection
from medatlas.platform.pagination import PageCursor
from medatlas.subject.type.partial_date import PartialDate
from medatlas.subject.type.subject import Subject

# is_synthetic is written as the literal `true`: nothing but synthetic subjects can be created, and
# the table's check constraint refuses anything else.
_COLUMNS = (
    "id, display_label, is_synthetic, purpose, recorded_sex, birth_date, birth_date_precision, "
    "synthetic_batch_id, created_at"
)


def _to_subject(row: dict[str, Any]) -> Subject:
    birth_date: date | None = row["birth_date"]
    return Subject(
        id=row["id"],
        display_label=row["display_label"],
        is_synthetic=row["is_synthetic"],
        purpose=row["purpose"],
        recorded_sex=row["recorded_sex"],
        birth_date=(
            PartialDate(start=birth_date, precision=row["birth_date_precision"])
            if birth_date is not None
            else None
        ),
        synthetic_batch_id=row["synthetic_batch_id"],
        created_at=row["created_at"],
    )


def insert(
    conn: Connection,
    *,
    display_label: str,
    recorded_sex: str | None,
    birth_date: PartialDate | None,
    synthetic_batch_id: UUID | None,
    purpose: str,
) -> Subject:
    row = conn.execute(
        f"""
        INSERT INTO subject
            (display_label, is_synthetic, recorded_sex, birth_date, birth_date_precision,
             synthetic_batch_id, purpose)
        VALUES (%s, true, %s, %s, %s, %s, %s)
        RETURNING {_COLUMNS}
        """,  # noqa: S608  (constant column list, no user input)
        (
            display_label,
            recorded_sex,
            birth_date.start if birth_date else None,
            birth_date.precision if birth_date else None,
            synthetic_batch_id,
            purpose,
        ),
    ).fetchone()
    assert row is not None  # noqa: S101  (the statement always yields a row)
    return _to_subject(row)


def get(conn: Connection, subject_id: UUID) -> Subject | None:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM subject WHERE id = %s",  # noqa: S608  (constant column list, no user input)
        (subject_id,),
    ).fetchone()
    return _to_subject(row) if row else None


def list_page(
    conn: Connection,
    limit: int,
    after: PageCursor | None,
    *,
    purpose: str = "research",
    synthetic_batch_id: UUID | None = None,
) -> list[Subject]:
    """Newest first. Fetches `limit + 1` rows so the caller can tell whether another page exists.

    `purpose` is `research`, `evaluation`, or `all`; a batch narrows the list to its own subjects.
    """
    conditions: list[str] = []
    params: list[Any] = []
    if purpose != "all":
        conditions.append("purpose = %s")
        params.append(purpose)
    if synthetic_batch_id is not None:
        conditions.append("synthetic_batch_id = %s")
        params.append(synthetic_batch_id)
    if after is not None:
        conditions.append("(created_at, id) < (%s, %s)")
        params.extend([after.created_at, after.id])
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    params.append(limit + 1)
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM subject{where} ORDER BY created_at DESC, id DESC LIMIT %s",  # noqa: S608  (constant text, values are bound parameters)
        params,
    ).fetchall()
    return [_to_subject(row) for row in rows]


def exists_in_batch(conn: Connection, synthetic_batch_id: UUID, display_label: str) -> bool:
    row = conn.execute(
        "SELECT 1 AS found FROM subject WHERE synthetic_batch_id = %s AND display_label = %s",
        (synthetic_batch_id, display_label),
    ).fetchone()
    return row is not None


def labels_for_batch(conn: Connection, synthetic_batch_id: UUID) -> dict[str, UUID]:
    """The subjects of a batch by their display label, so a load that stopped can be resumed."""
    rows = conn.execute(
        "SELECT id, display_label FROM subject WHERE synthetic_batch_id = %s",
        (synthetic_batch_id,),
    ).fetchall()
    return {row["display_label"]: row["id"] for row in rows}


def display_labels(conn: Connection, subject_ids: Sequence[UUID]) -> dict[UUID, str]:
    rows = conn.execute(
        "SELECT id, display_label FROM subject WHERE id = ANY(%s)", (list(subject_ids),)
    ).fetchall()
    return {row["id"]: row["display_label"] for row in rows}
