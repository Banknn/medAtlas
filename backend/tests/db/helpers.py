"""Small SQL helpers for database tests. They insert valid rows so each test can break one rule."""

import hashlib
from datetime import UTC, datetime, timedelta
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


_QUEUED_AT = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


def new_run(
    conn: Connection,
    version_id: UUID,
    *,
    status: str = "queued",
    **columns: Any,
) -> UUID:
    """Insert a processing run in `status` with timestamps and an error code that agree with it."""
    values: dict[str, Any] = {
        "stage": "parse",
        "document_version_id": version_id,
        "status": status,
        "attempt": 1,
        "component_name": "plain_text",
        "component_version": "1",
        "queued_at": _QUEUED_AT,
        "started_at": None if status == "queued" else _QUEUED_AT + timedelta(minutes=1),
        "finished_at": (
            _QUEUED_AT + timedelta(minutes=2) if status in {"succeeded", "failed"} else None
        ),
        "error_code": "internal_error" if status == "failed" else None,
        **columns,
    }
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO processing_run ({names}) VALUES ({marks}) RETURNING id",  # noqa: S608  (constant column list, no user input)
        list(values.values()),
    ).fetchone()
    assert row is not None
    run_id: UUID = row["id"]
    return run_id


def new_segment(
    conn: Connection,
    version_id: UUID,
    run_id: UUID,
    *,
    kind: str = "paragraph",
    ordinal: int = 1,
    path: str = "p1",
    text: str = "Synthetic paragraph.",
    **columns: Any,
) -> UUID:
    values: dict[str, Any] = {
        "document_version_id": version_id,
        "parse_run_id": run_id,
        "kind": kind,
        "ordinal": ordinal,
        "path": path,
        "text": text,
        **columns,
    }
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO segment ({names}) VALUES ({marks}) RETURNING id",  # noqa: S608  (constant column list, no user input)
        list(values.values()),
    ).fetchone()
    assert row is not None
    segment_id: UUID = row["id"]
    return segment_id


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


def new_extract_run(
    conn: Connection,
    version_id: UUID,
    parent_run_id: UUID,
    prompt_version_id: UUID,
    *,
    status: str = "queued",
    **columns: Any,
) -> UUID:
    """Insert an `extract` run on the output of `parent_run_id` (a parse of the same version)."""
    values: dict[str, Any] = {
        "stage": "extract",
        "component_name": "extract_conditions",
        "component_version": "1",
        "parent_run_id": parent_run_id,
        "prompt_version_id": prompt_version_id,
        "provider": "replay",
        "model": "recorded-model-1",
        **columns,
    }
    return new_run(conn, version_id, status=status, **values)


def new_chunk_run(
    conn: Connection,
    version_id: UUID,
    parent_run_id: UUID,
    *,
    status: str = "queued",
    **columns: Any,
) -> UUID:
    """Insert a `chunk` run on the output of `parent_run_id` (a parse of the same version)."""
    values: dict[str, Any] = {
        "stage": "chunk",
        "component_name": "chunk_text",
        "component_version": "1",
        "parent_run_id": parent_run_id,
        **columns,
    }
    return new_run(conn, version_id, status=status, **values)


def new_chunk(
    conn: Connection,
    run_id: UUID,
    version_id: UUID,
    parse_run_id: UUID,
    segment_id: UUID,
    *,
    start_offset: int = 0,
    end_offset: int | None = None,
    text: str = "Synthetic paragraph.",
    **columns: Any,
) -> UUID:
    """Insert a chunk: `text` from `start_offset` (the caller keeps the two true to the segment)."""
    values: dict[str, Any] = {
        "processing_run_id": run_id,
        "document_version_id": version_id,
        "parse_run_id": parse_run_id,
        "segment_id": segment_id,
        "start_offset": start_offset,
        "end_offset": start_offset + len(text) if end_offset is None else end_offset,
        "text": text,
        **columns,
    }
    names = ", ".join(values)
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO text_chunk ({names}) VALUES ({marks}) RETURNING id",  # noqa: S608  (constant column list, no user input)
        list(values.values()),
    ).fetchone()
    assert row is not None
    chunk_id: UUID = row["id"]
    return chunk_id


def new_embed_run(
    conn: Connection,
    version_id: UUID,
    parent_run_id: UUID,
    *,
    status: str = "queued",
    **columns: Any,
) -> UUID:
    """Insert an `embed` run on the output of `parent_run_id` (a chunk run of the same version)."""
    values: dict[str, Any] = {
        "stage": "embed",
        "component_name": "embed_chunks",
        "component_version": "1",
        "parent_run_id": parent_run_id,
        "provider": "fake-embedding",
        "model": "fake-char-pattern@1",
        **columns,
    }
    return new_run(conn, version_id, status=status, **values)


def new_embedding(
    conn: Connection,
    run_id: UUID,
    chunk_id: UUID,
    chunk_run_id: UUID,
    *,
    vector: list[float | None] | str | None = None,
    dimension: int | None = None,
    model: str = "fake-char-pattern@1",
    **columns: Any,
) -> UUID:
    """Insert an embedding. `vector` is a list, or an array literal such as `[0:2]={1,2,3}`.

    The default is three elements. The dimension is the length of a list unless the caller gives
    one (a test breaks that rule); an array literal needs the dimension given.
    """
    elements: list[float | None] | str = [1.0, 0.0, -1.0] if vector is None else vector
    assert dimension is not None or not isinstance(elements, str), "give the dimension of a literal"
    values: dict[str, Any] = {
        "text_chunk_id": chunk_id,
        "chunk_run_id": chunk_run_id,
        "processing_run_id": run_id,
        "model": model,
        "dimension": dimension if dimension is not None else len(elements),
        **columns,
    }
    names = ", ".join([*values, "vector"])
    marks = ", ".join(["%s"] * len(values))
    row = conn.execute(
        f"INSERT INTO embedding ({names}) VALUES ({marks}, %s::double precision[]) RETURNING id",  # noqa: S608  (constant column list, no user input)
        [*values.values(), elements],
    ).fetchone()
    assert row is not None
    embedding_id: UUID = row["id"]
    return embedding_id
