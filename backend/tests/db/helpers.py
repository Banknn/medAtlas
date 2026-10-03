"""Small SQL helpers for database tests. They insert valid rows so each test can break one rule."""

import hashlib
from typing import Any
from uuid import UUID

from medatlas.platform.actor import LOCAL_USER_ID
from medatlas.platform.db import Connection


def new_subject(conn: Connection, label: str = "SYN-TEST", **columns: Any) -> UUID:
    values: dict[str, Any] = {"display_label": label, "is_synthetic": True, **columns}
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO subject ({names}) VALUES ({marks}) RETURNING id",  # noqa: S608  (constant column list, no user input)
        list(values.values()),
    ).fetchone()
    assert row is not None
    subject_id: UUID = row["id"]
    return subject_id


def new_document(conn: Connection, subject_id: UUID | None = None, **columns: Any) -> UUID:
    values: dict[str, Any] = {
        "subject_id": subject_id,
        "subject_state": "assigned" if subject_id else "unassigned",
        "document_type": "note",
        "is_synthetic": True,
        **columns,
    }
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO document ({names}) VALUES ({marks}) RETURNING id",  # noqa: S608  (constant column list, no user input)
        list(values.values()),
    ).fetchone()
    assert row is not None
    document_id: UUID = row["id"]
    return document_id


def new_version(
    conn: Connection,
    document_id: UUID,
    *,
    number: int = 1,
    content: bytes = b"Synthetic text.",
    **columns: Any,
) -> UUID:
    digest = hashlib.sha256(content).hexdigest()
    values: dict[str, Any] = {
        "document_id": document_id,
        "version_number": number,
        "content_hash": digest,
        "storage_ref": f"sha256/{digest[:2]}/{digest}",
        "media_type": "text/plain",
        "size_bytes": len(content),
        "original_filename": "note.txt",
        "ingested_by": LOCAL_USER_ID,
        **columns,
    }
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO document_version ({names}) VALUES ({marks}) RETURNING id",  # noqa: S608  (constant column list, no user input)
        list(values.values()),
    ).fetchone()
    assert row is not None
    version_id: UUID = row["id"]
    return version_id


def new_assignment(
    conn: Connection,
    document_id: UUID,
    subject_id: UUID,
    **columns: Any,
) -> UUID:
    values: dict[str, Any] = {
        "document_id": document_id,
        "action": "assign",
        "previous_subject_id": None,
        "subject_id": subject_id,
        "assigned_by": LOCAL_USER_ID,
        **columns,
    }
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO document_subject_assignment ({names}) VALUES ({marks}) RETURNING id",  # noqa: S608  (constant column list, no user input)
        list(values.values()),
    ).fetchone()
    assert row is not None
    assignment_id: UUID = row["id"]
    return assignment_id
