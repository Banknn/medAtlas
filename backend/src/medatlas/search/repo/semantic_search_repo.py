"""SQL for finding passages by meaning: the vectors of a subject's embedded chunks, for a scan.

Only the chunks of each version's **latest succeeded chunk run** are in scope (as for keyword
search, so a version that was chunked again is not found twice), and only their embeddings by the
configured model, made by an embed run that succeeded (ADR-0025 D5). A document with no subject
has no place in a subject's search. Read-only: it joins `segment`, `document_version`, `document`,
and `processing_run`, which other modules own, as ARCHITECTURE section 3.3 allows a clearly named
read-only query to do.

The scan has **no SQL ordering of rows that carry vectors** (D6): the order is made in Python from
the keys the scan returns. The scope and the filters are the same as `passage_search_repo`'s; they
are written out again here so that keyword search stays exactly as M11 left it.
"""

from collections.abc import Iterator, Sequence
from datetime import date
from typing import Any
from uuid import UUID

from medatlas.platform.db import Connection
from medatlas.search.type.embedding import SCAN_BATCH_SIZE
from medatlas.search.type.semantic import Coverage, ScanRow

# Where a semantic or hybrid request reads one snapshot of the database (ADR-0025 D8, P-17 = M2,
# decided 2026-11-02). It must be the first statement of its transaction; PostgreSQL refuses it
# after any query (`25001`, planning record 6.24, probe T3). With it the transaction is read-only,
# so a write is refused (`25006`), and it ends with the transaction, leaving nothing on the pooled
# connection.
CONSISTENT_READ = "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"

# A version's document date is the first day of the period it was recorded for, and its precision
# says how long the period is (the same rule as `passage_search_repo`).
_PERIOD_END = """
    CASE v.document_date_precision
        WHEN 'year' THEN (v.document_date + interval '1 year' - interval '1 day')::date
        WHEN 'month' THEN (v.document_date + interval '1 month' - interval '1 day')::date
        ELSE v.document_date
    END
"""

_CURRENT_RUNS = """
    current_runs AS (
        SELECT DISTINCT ON (r.document_version_id)
               r.id AS run_id, r.document_version_id
        FROM processing_run AS r
        JOIN document_version AS rv ON rv.id = r.document_version_id
        JOIN document AS rd ON rd.id = rv.document_id
        WHERE r.stage = 'chunk' AND r.status = 'succeeded'
          AND rd.subject_id = %(subject)s
        ORDER BY r.document_version_id, r.finished_at DESC, r.id DESC
    )
"""

# The filters narrow; none of them widens beyond the subject. A version with no document date is
# neither inside nor outside a range, and is never removed by one.
_FILTERS = f"""
    d.subject_id = %(subject)s
    AND (%(types)s::text[] IS NULL OR d.document_type = ANY(%(types)s::text[]))
    AND (v.document_date IS NULL
         OR ((%(date_from)s::date IS NULL OR {_PERIOD_END} >= %(date_from)s::date)
             AND (%(date_to)s::date IS NULL OR v.document_date <= %(date_to)s::date)))
"""


def begin_consistent_read(conn: Connection) -> None:
    """Make the rest of this transaction read one snapshot, read-only. Call it first."""
    conn.execute(CONSISTENT_READ)


def _scope(
    subject_id: UUID,
    model: str,
    document_types: Sequence[str] | None,
    date_from: date | None,
    date_to: date | None,
) -> dict[str, Any]:
    return {
        "subject": subject_id,
        "model": model,
        "types": list(document_types) if document_types is not None else None,
        "date_from": date_from,
        "date_to": date_to,
    }


def scan(
    conn: Connection,
    *,
    subject_id: UUID,
    model: str,
    document_types: Sequence[str] | None,
    date_from: date | None,
    date_to: date | None,
    batch_size: int = SCAN_BATCH_SIZE,
) -> Iterator[list[ScanRow]]:
    """The embedded passages in scope with their vectors, `batch_size` rows at a time, in no order.

    A named server-side cursor, so the whole result is not sent at once (a plain cursor transfers
    all of it). The caller must consume the iterator inside the transaction that made the cursor.
    """
    with conn.cursor(name="semantic_scan") as cursor:
        cursor.execute(
            f"""
            WITH {_CURRENT_RUNS}
            SELECT c.id AS chunk_id, e.vector, d.created_at, v.version_number,
                   s.ordinal AS segment_ordinal, c.start_offset, v.content_hash
            FROM text_chunk AS c
            JOIN current_runs AS cr ON cr.run_id = c.processing_run_id
            JOIN embedding AS e ON e.text_chunk_id = c.id AND e.model = %(model)s
            JOIN processing_run AS er ON er.id = e.processing_run_id AND er.status = 'succeeded'
            JOIN segment AS s ON s.id = c.segment_id
            JOIN document_version AS v ON v.id = c.document_version_id
            JOIN document AS d ON d.id = v.document_id
            WHERE {_FILTERS}
            """,  # noqa: S608  (constant fragments, values are bound parameters)
            _scope(subject_id, model, document_types, date_from, date_to),
        )
        while rows := cursor.fetchmany(batch_size):
            yield [
                ScanRow(
                    chunk_id=row["chunk_id"],
                    vector=row["vector"],
                    created_at=row["created_at"],
                    version_number=row["version_number"],
                    segment_ordinal=row["segment_ordinal"],
                    start_offset=row["start_offset"],
                    content_hash=row["content_hash"],
                )
                for row in rows
            ]


def coverage(
    conn: Connection,
    *,
    subject_id: UUID,
    model: str,
    document_types: Sequence[str] | None,
    date_from: date | None,
    date_to: date | None,
) -> Coverage:
    """How many passages in scope the model has embedded, and how many it has not."""
    row = conn.execute(
        f"""
        WITH {_CURRENT_RUNS}
        SELECT count(*) FILTER (WHERE er.id IS NOT NULL) AS embedded,
               count(*) FILTER (WHERE er.id IS NULL) AS not_embedded
        FROM text_chunk AS c
        JOIN current_runs AS cr ON cr.run_id = c.processing_run_id
        JOIN document_version AS v ON v.id = c.document_version_id
        JOIN document AS d ON d.id = v.document_id
        LEFT JOIN embedding AS e ON e.text_chunk_id = c.id AND e.model = %(model)s
        LEFT JOIN processing_run AS er ON er.id = e.processing_run_id AND er.status = 'succeeded'
        WHERE {_FILTERS}
        """,  # noqa: S608  (constant fragments, values are bound parameters)
        _scope(subject_id, model, document_types, date_from, date_to),
    ).fetchone()
    assert row is not None  # noqa: S101  (an aggregate query always returns one row)
    return Coverage(embedded=row["embedded"], not_embedded=row["not_embedded"])


def passages(conn: Connection, chunk_ids: Sequence[UUID]) -> dict[UUID, dict[str, Any]]:
    """The fields of the winning passages (text, segment, document, offsets), by chunk id."""
    if not chunk_ids:
        return {}
    rows = conn.execute(
        """
        SELECT c.id AS chunk_id, c.text, c.start_offset, c.end_offset,
               s.id AS segment_id, s.path AS segment_path, s.ordinal AS segment_ordinal,
               v.id AS version_id, v.version_number, v.original_filename AS file_name,
               v.document_date, v.document_date_precision,
               d.id AS document_id, d.document_type
        FROM text_chunk AS c
        JOIN segment AS s ON s.id = c.segment_id
        JOIN document_version AS v ON v.id = c.document_version_id
        JOIN document AS d ON d.id = v.document_id
        WHERE c.id = ANY(%s)
        """,
        (list(chunk_ids),),
    ).fetchall()
    return {row["chunk_id"]: row for row in rows}
