"""Helpers for tests of search by meaning: versions with chunks and embeddings that a test sets.

They insert valid rows with plain SQL, so each test chooses the vectors, the runs, and the keys that
order a passage, without a model in the way.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import psycopg

from medatlas.platform.db import Connection
from tests.db.helpers import (
    new_chunk,
    new_chunk_run,
    new_document,
    new_embed_run,
    new_embedding,
    new_run,
    new_segment,
    new_version,
)

MODEL = "fake-char-pattern@1"
_BASE = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


@dataclass(frozen=True)
class Added:
    """What `add_version` or `add_rechunk` made."""

    document_id: UUID
    version_id: UUID
    parse_run_id: UUID
    chunk_run_id: UUID
    chunk_ids: tuple[UUID, ...]
    embed_run_id: UUID | None


def _unit_vectors(count: int) -> tuple[list[float], ...]:
    """A different unit vector of three elements for each of the first three texts, then again."""
    return tuple([1.0 if i == index % 3 else 0.0 for i in range(3)] for index in range(count))


def _chunks(
    conn: Connection,
    version_id: UUID,
    parse_id: UUID,
    *,
    texts: tuple[str, ...],
    vectors: tuple[list[float], ...] | None,
    first_ordinal: int,
    one_segment: bool,
    component_version: str,
    finished_minutes: int,
    model: str,
    embed: str | None,
) -> Added:
    chunk_run_id = new_chunk_run(
        conn,
        version_id,
        parse_id,
        status="succeeded",
        component_version=component_version,
        finished_at=_BASE + timedelta(minutes=finished_minutes),
        started_at=_BASE + timedelta(minutes=finished_minutes - 1),
    )
    chunk_ids: list[UUID] = []
    if one_segment:
        segment_id = new_segment(
            conn,
            version_id,
            parse_id,
            ordinal=first_ordinal,
            path=f"p{first_ordinal}",
            text=" ".join(texts),
        )
        start = 0
        for text in texts:
            chunk_ids.append(
                new_chunk(
                    conn,
                    chunk_run_id,
                    version_id,
                    parse_id,
                    segment_id,
                    start_offset=start,
                    text=text,
                )
            )
            start += len(text) + 1
    else:
        for index, text in enumerate(texts):
            ordinal = first_ordinal + index
            segment_id = new_segment(
                conn, version_id, parse_id, ordinal=ordinal, path=f"p{ordinal}", text=text
            )
            chunk_ids.append(
                new_chunk(conn, chunk_run_id, version_id, parse_id, segment_id, text=text)
            )
    embed_run_id: UUID | None = None
    if embed is not None:
        embed_run_id = new_embed_run(conn, version_id, chunk_run_id, status=embed, model=model)
        for chunk_id, vector in zip(chunk_ids, vectors or _unit_vectors(len(texts)), strict=True):
            new_embedding(
                conn,
                embed_run_id,
                chunk_id,
                chunk_run_id,
                vector=list(vector),
                model=model,
            )
    return Added(
        document_id=UUID(int=0),
        version_id=version_id,
        parse_run_id=parse_id,
        chunk_run_id=chunk_run_id,
        chunk_ids=tuple(chunk_ids),
        embed_run_id=embed_run_id,
    )


def add_version(
    conn: Connection,
    subject_id: UUID,
    *,
    texts: tuple[str, ...] = ("synthetic passage",),
    vectors: tuple[list[float], ...] | None = None,
    document_id: UUID | None = None,
    number: int = 1,
    content: bytes | None = None,
    document_type: str = "note",
    document_created: int = 0,
    document_date: tuple[str, str] | None = None,
    model: str = MODEL,
    embed: str | None = "succeeded",
    one_segment: bool = False,
) -> Added:
    """A version with a parse, a succeeded chunk run, one chunk per text, and an embed run.

    Each text is its own segment, in order, unless `one_segment` puts them in one segment (separated
    by a space) so that the chunks differ only by their offset. `vectors` has one vector per text
    (the default is a different unit vector for each of the first three); `embed=None` makes no
    embed run, and any other value is the status of the embed run that owns the vectors.
    `document_created` is the number of days after a fixed day that the document was created.
    """
    if document_id is None:
        document_id = new_document(
            conn,
            subject_id,
            document_type=document_type,
            created_at=_BASE + timedelta(days=document_created),
        )
    columns: dict[str, object] = {}
    if document_date is not None:
        columns = {"document_date": document_date[0], "document_date_precision": document_date[1]}
    version_id = new_version(
        conn,
        document_id,
        number=number,
        content=content if content is not None else f"{document_id}-{number}".encode(),
        **columns,
    )
    parse_id = new_run(conn, version_id, status="succeeded")
    added = _chunks(
        conn,
        version_id,
        parse_id,
        texts=texts,
        vectors=vectors,
        first_ordinal=1,
        one_segment=one_segment,
        component_version="1",
        finished_minutes=2,
        model=model,
        embed=embed,
    )
    return Added(**{**added.__dict__, "document_id": document_id})


def add_rechunk(
    conn: Connection,
    earlier: Added,
    *,
    texts: tuple[str, ...],
    vectors: tuple[list[float], ...] | None = None,
    model: str = MODEL,
    embed: str | None = None,
) -> Added:
    """Chunk the same parse of the same version again, later: these are its latest chunks."""
    again = _chunks(
        conn,
        earlier.version_id,
        earlier.parse_run_id,
        texts=texts,
        vectors=vectors,
        first_ordinal=100,
        one_segment=False,
        component_version="2",
        finished_minutes=30,
        model=model,
        embed=embed,
    )
    return Added(**{**again.__dict__, "document_id": earlier.document_id})


def embed_in_another_session(
    url: str,
    version_id: UUID,
    chunk_run_id: UUID,
    chunk_id: UUID,
    model: str = MODEL,
    vector: list[float] | None = None,
) -> None:
    """Commit an embed run and one embedding of a chunk from a connection of its own (autocommit),
    as another session would while a search is reading. The default vector has three elements."""
    elements = vector if vector is not None else [1.0, 0.0, 0.0]
    with psycopg.connect(url, autocommit=True) as other:
        row = other.execute(
            """
            INSERT INTO processing_run
                (stage, document_version_id, status, attempt, component_name, component_version,
                 queued_at, started_at, finished_at, parent_run_id, provider, model)
            VALUES ('embed', %s, 'succeeded', 1, 'embed_chunks', '1', now(), now(), now(), %s,
                    'fake-embedding', %s)
            RETURNING id
            """,
            (version_id, chunk_run_id, model),
        ).fetchone()
        assert row is not None
        other.execute(
            """
            INSERT INTO embedding
                (text_chunk_id, chunk_run_id, processing_run_id, model, dimension, vector)
            VALUES (%s, %s, %s, %s, %s, %s::double precision[])
            """,
            (chunk_id, chunk_run_id, row[0], model, len(elements), elements),
        )
