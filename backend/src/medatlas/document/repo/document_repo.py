"""SQL for the document table. Persistence only: no decisions about what the results mean.

A document is always read together with its latest version and its version count, which are the
two things every list and detail view needs.
"""

from typing import Any
from uuid import UUID

from medatlas.document.repo.document_version_repo import partial_date
from medatlas.document.type.document import Document, DocumentLock, DocumentVersion
from medatlas.platform.db import Connection
from medatlas.platform.pagination import PageCursor

# Every document has at least one version (they are created together, in one transaction), so the
# lateral join always finds a row. Version columns are prefixed `v_`.
_SELECT = """
    SELECT d.id, d.subject_id, d.subject_state, d.document_type, d.source_description,
           d.is_synthetic, d.synthetic_batch_id, d.created_at,
           (SELECT count(*) FROM document_version c WHERE c.document_id = d.id) AS version_count,
           v.id AS v_id, v.document_id AS v_document_id, v.version_number AS v_version_number,
           v.content_hash AS v_content_hash, v.storage_ref AS v_storage_ref,
           v.media_type AS v_media_type, v.size_bytes AS v_size_bytes,
           v.original_filename AS v_original_filename, v.ingested_at AS v_ingested_at,
           v.ingested_by AS v_ingested_by, v.document_date AS v_document_date,
           v.document_date_precision AS v_document_date_precision
    FROM document d
    JOIN LATERAL (
        SELECT * FROM document_version
        WHERE document_id = d.id
        ORDER BY version_number DESC
        LIMIT 1
    ) v ON true
"""


def _to_document(row: dict[str, Any]) -> Document:
    return Document(
        id=row["id"],
        subject_id=row["subject_id"],
        subject_state=row["subject_state"],
        document_type=row["document_type"],
        source_description=row["source_description"],
        is_synthetic=row["is_synthetic"],
        synthetic_batch_id=row["synthetic_batch_id"],
        created_at=row["created_at"],
        version_count=row["version_count"],
        latest_version=DocumentVersion(
            id=row["v_id"],
            document_id=row["v_document_id"],
            version_number=row["v_version_number"],
            content_hash=row["v_content_hash"],
            storage_ref=row["v_storage_ref"],
            media_type=row["v_media_type"],
            size_bytes=row["v_size_bytes"],
            original_filename=row["v_original_filename"],
            ingested_at=row["v_ingested_at"],
            ingested_by=row["v_ingested_by"],
            document_date=partial_date(row["v_document_date"], row["v_document_date_precision"]),
        ),
    )


def insert(
    conn: Connection,
    *,
    subject_id: UUID | None,
    subject_state: str,
    document_type: str,
    source_description: str | None,
    synthetic_batch_id: UUID | None,
) -> UUID:
    """Insert a document and return its id. `is_synthetic` is always true (the DB checks it)."""
    row = conn.execute(
        """
        INSERT INTO document
            (subject_id, subject_state, document_type, source_description, is_synthetic,
             synthetic_batch_id)
        VALUES (%s, %s, %s, %s, true, %s)
        RETURNING id
        """,
        (subject_id, subject_state, document_type, source_description, synthetic_batch_id),
    ).fetchone()
    assert row is not None  # noqa: S101  (the statement always yields a row)
    document_id: UUID = row["id"]
    return document_id


def exists(conn: Connection, document_id: UUID) -> bool:
    row = conn.execute("SELECT 1 AS found FROM document WHERE id = %s", (document_id,)).fetchone()
    return row is not None


def get(conn: Connection, document_id: UUID) -> Document | None:
    row = conn.execute(_SELECT + " WHERE d.id = %s", (document_id,)).fetchone()
    return _to_document(row) if row else None


def lock(conn: Connection, document_id: UUID) -> DocumentLock | None:
    """Lock the document row until the transaction ends, so concurrent changes to it queue up."""
    row = conn.execute(
        "SELECT id, subject_id, subject_state FROM document WHERE id = %s FOR UPDATE",
        (document_id,),
    ).fetchone()
    if row is None:
        return None
    return DocumentLock(
        id=row["id"], subject_id=row["subject_id"], subject_state=row["subject_state"]
    )


def batch_of(conn: Connection, document_id: UUID) -> UUID | None:
    """The synthetic batch a document came from, if any."""
    row = conn.execute(
        "SELECT synthetic_batch_id FROM document WHERE id = %s", (document_id,)
    ).fetchone()
    batch_id: UUID | None = row["synthetic_batch_id"] if row else None
    return batch_id


def set_subject(conn: Connection, document_id: UUID, subject_id: UUID) -> None:
    conn.execute(
        "UPDATE document SET subject_id = %s, subject_state = 'assigned' WHERE id = %s",
        (subject_id, document_id),
    )


def list_page(
    conn: Connection,
    *,
    limit: int,
    after: PageCursor | None,
    subject_id: UUID | None,
    subject_state: str | None,
    purpose: str = "all",
) -> list[Document]:
    """Newest first, optionally filtered. Fetches `limit + 1` rows to detect a next page.

    `purpose` keeps out the documents of subjects with the other purpose (`research`, `evaluation`,
    or `all`); a document with no subject is a research document. A read-only look at `subject`,
    named here as ARCHITECTURE section 3.3 asks.
    """
    conditions: list[str] = []
    params: list[Any] = []
    if purpose == "research":
        conditions.append(
            "(d.subject_id IS NULL OR d.subject_id IN"
            " (SELECT s.id FROM subject AS s WHERE s.purpose = 'research'))"
        )
    elif purpose == "evaluation":
        conditions.append(
            "d.subject_id IN (SELECT s.id FROM subject AS s WHERE s.purpose = 'evaluation')"
        )
    if subject_id is not None:
        conditions.append("d.subject_id = %s")
        params.append(subject_id)
    if subject_state is not None:
        conditions.append("d.subject_state = %s")
        params.append(subject_state)
    if after is not None:
        conditions.append("(d.created_at, d.id) < (%s, %s)")
        params.extend([after.created_at, after.id])
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    params.append(limit + 1)
    rows = conn.execute(
        _SELECT + where + " ORDER BY d.created_at DESC, d.id DESC LIMIT %s",
        params,
    ).fetchall()
    return [_to_document(row) for row in rows]
