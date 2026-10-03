"""SQL for the document_subject_assignment table: an append-only history (insert and read only)."""

from typing import Any
from uuid import UUID

from medatlas.document.type.document import DocumentAssignment
from medatlas.platform.db import Connection

_COLUMNS = (
    "id, document_id, action, previous_subject_id, subject_id, assigned_by, assigned_at, reason"
)


def _to_assignment(row: dict[str, Any]) -> DocumentAssignment:
    return DocumentAssignment(
        id=row["id"],
        document_id=row["document_id"],
        action=row["action"],
        previous_subject_id=row["previous_subject_id"],
        subject_id=row["subject_id"],
        assigned_by=row["assigned_by"],
        assigned_at=row["assigned_at"],
        reason=row["reason"],
    )


def insert(
    conn: Connection,
    *,
    document_id: UUID,
    action: str,
    previous_subject_id: UUID | None,
    subject_id: UUID,
    assigned_by: UUID,
    reason: str | None,
) -> DocumentAssignment:
    row = conn.execute(
        f"""
        INSERT INTO document_subject_assignment
            (document_id, action, previous_subject_id, subject_id, assigned_by, reason)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING {_COLUMNS}
        """,  # noqa: S608  (constant column list, no user input)
        (document_id, action, previous_subject_id, subject_id, assigned_by, reason),
    ).fetchone()
    assert row is not None  # noqa: S101  (the statement always yields a row)
    return _to_assignment(row)


def list_for_document(conn: Connection, document_id: UUID) -> list[DocumentAssignment]:
    """Oldest first: the order in which ownership changed."""
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM document_subject_assignment WHERE document_id = %s "  # noqa: S608  (constant column list, no user input)
        "ORDER BY assigned_at, id",
        (document_id,),
    ).fetchall()
    return [_to_assignment(row) for row in rows]
