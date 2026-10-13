"""SQL for the document_version table. Persistence only."""

from typing import Any
from uuid import UUID

from medatlas.document.type.document import DocumentVersion
from medatlas.platform.db import Connection

_COLUMNS = (
    "id, document_id, version_number, content_hash, storage_ref, media_type, size_bytes, "
    "original_filename, ingested_at, ingested_by"
)


def to_version(row: dict[str, Any]) -> DocumentVersion:
    return DocumentVersion(
        id=row["id"],
        document_id=row["document_id"],
        version_number=row["version_number"],
        content_hash=row["content_hash"],
        storage_ref=row["storage_ref"],
        media_type=row["media_type"],
        size_bytes=row["size_bytes"],
        original_filename=row["original_filename"],
        ingested_at=row["ingested_at"],
        ingested_by=row["ingested_by"],
    )


def insert(
    conn: Connection,
    *,
    document_id: UUID,
    version_number: int,
    content_hash: str,
    storage_ref: str,
    media_type: str,
    size_bytes: int,
    original_filename: str,
    ingested_by: UUID,
) -> DocumentVersion:
    row = conn.execute(
        f"""
        INSERT INTO document_version
            (document_id, version_number, content_hash, storage_ref, media_type, size_bytes,
             original_filename, ingested_by)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING {_COLUMNS}
        """,  # noqa: S608  (constant column list, no user input)
        (
            document_id,
            version_number,
            content_hash,
            storage_ref,
            media_type,
            size_bytes,
            original_filename,
            ingested_by,
        ),
    ).fetchone()
    assert row is not None  # noqa: S101  (the statement always yields a row)
    return to_version(row)


def next_version_number(conn: Connection, document_id: UUID) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(version_number), 0) + 1 AS next FROM document_version "
        "WHERE document_id = %s",
        (document_id,),
    ).fetchone()
    assert row is not None  # noqa: S101  (the statement always yields a row)
    return int(row["next"])


def get_by_hash(conn: Connection, document_id: UUID, content_hash: str) -> DocumentVersion | None:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM document_version WHERE document_id = %s AND content_hash = %s",  # noqa: S608  (constant column list, no user input)
        (document_id, content_hash),
    ).fetchone()
    return to_version(row) if row else None


def get_by_id(conn: Connection, version_id: UUID) -> DocumentVersion | None:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM document_version WHERE id = %s",  # noqa: S608  (constant column list, no user input)
        (version_id,),
    ).fetchone()
    return to_version(row) if row else None


def get(conn: Connection, document_id: UUID, version_id: UUID) -> DocumentVersion | None:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM document_version WHERE document_id = %s AND id = %s",  # noqa: S608  (constant column list, no user input)
        (document_id, version_id),
    ).fetchone()
    return to_version(row) if row else None


def list_for_document(conn: Connection, document_id: UUID) -> list[DocumentVersion]:
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM document_version WHERE document_id = %s ORDER BY version_number",  # noqa: S608  (constant column list, no user input)
        (document_id,),
    ).fetchall()
    return [to_version(row) for row in rows]
