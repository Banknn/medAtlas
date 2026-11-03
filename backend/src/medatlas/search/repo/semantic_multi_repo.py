"""SQL for finding passages by meaning across several subjects at once: for the evaluation only.

The retrieval evaluation asks every query across the subjects of a batch it made (ADR-0025 D13), and
`semantic_search_repo` takes one subject. These two functions are `scan` and `coverage` with the
subject test changed from one id to a list; nothing in the API reaches them (ADR-0025 D9, "the
internal variants are unreachable from the API"; a boundary test pins that).

The scope (the latest succeeded chunk run of each version) and the filters are not written out a
second time: they are the fragments of `semantic_search_repo`, with the one subject test rewritten,
so the two cannot drift apart. The module refuses to load if a fragment is no longer shaped as that
rewrite expects, rather than search a different scope. The SELECT lists are written out here, as
`semantic_search_repo` writes its own.

The scan has **no SQL ordering of rows that carry vectors** (D6), as there.
"""

from collections.abc import Iterator, Sequence
from datetime import date
from typing import Any
from uuid import UUID

from medatlas.platform.db import Connection
from medatlas.search.repo import semantic_search_repo
from medatlas.search.type.embedding import SCAN_BATCH_SIZE
from medatlas.search.type.semantic import Coverage, ScanRow

_ONE_SUBJECT = "= %(subject)s"
_SUBJECT_LIST = "= ANY(%(subjects)s::uuid[])"


def _for_subjects(fragment: str) -> str:
    """`fragment` with its single subject test applied to a list of subjects instead."""
    if fragment.count(_ONE_SUBJECT) != 1:
        raise RuntimeError("semantic_search_repo no longer tests the subject the way this expects")
    rewritten = fragment.replace(_ONE_SUBJECT, _SUBJECT_LIST)
    if "%(subject)s" in rewritten:
        raise RuntimeError("semantic_search_repo names the subject somewhere this does not rewrite")
    return rewritten


# The private names are the closed module's own fragments; reading them is the point (see above).
_CURRENT_RUNS = _for_subjects(semantic_search_repo._CURRENT_RUNS)
_FILTERS = _for_subjects(semantic_search_repo._FILTERS)


def _scope(
    subject_ids: Sequence[UUID],
    model: str,
    document_types: Sequence[str] | None,
    date_from: date | None,
    date_to: date | None,
) -> dict[str, Any]:
    if not subject_ids:
        raise ValueError("a search across subjects needs at least one subject")
    return {
        "subjects": list(subject_ids),
        "model": model,
        "types": list(document_types) if document_types is not None else None,
        "date_from": date_from,
        "date_to": date_to,
    }


def scan_subjects(
    conn: Connection,
    *,
    subject_ids: Sequence[UUID],
    model: str,
    document_types: Sequence[str] | None,
    date_from: date | None,
    date_to: date | None,
    batch_size: int = SCAN_BATCH_SIZE,
) -> Iterator[list[ScanRow]]:
    """The embedded passages of these subjects in scope with their vectors, in no order.

    As `semantic_search_repo.scan`: a named server-side cursor, `batch_size` rows at a time, to be
    consumed inside the transaction that made it. Raises `ValueError` for no subject.
    """
    scope = _scope(subject_ids, model, document_types, date_from, date_to)
    with conn.cursor(name="semantic_scan_subjects") as cursor:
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
            scope,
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


def coverage_subjects(
    conn: Connection,
    *,
    subject_ids: Sequence[UUID],
    model: str,
    document_types: Sequence[str] | None,
    date_from: date | None,
    date_to: date | None,
) -> Coverage:
    """How many passages in scope the model has embedded, and how many it has not: all subjects."""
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
        _scope(subject_ids, model, document_types, date_from, date_to),
    ).fetchone()
    assert row is not None  # noqa: S101  (an aggregate query always returns one row)
    return Coverage(embedded=row["embedded"], not_embedded=row["not_embedded"])
