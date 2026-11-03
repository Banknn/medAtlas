"""SQL for finding passages: the chunks of a subject's documents that contain the words asked for.

Only the chunks of each version's **latest succeeded chunk run** are searched, so a version that was
chunked again is not found twice. A document with no subject has no place in a subject's search,
and is never chunked (ADR-0005). Read-only: it joins `segment`, `document_version`, `document`, and
`processing_run`, which other modules own, as ARCHITECTURE section 3.3 allows a clearly named
read-only query to do.
"""

from collections.abc import Sequence
from datetime import date
from typing import Any
from uuid import UUID

from medatlas.platform.db import Connection
from medatlas.search.repo.query_repo import CONFIG

# A version's document date is the first day of the period it was recorded for, and its precision
# says how long the period is.
_PERIOD_END = """
    CASE v.document_date_precision
        WHEN 'year' THEN (v.document_date + interval '1 year' - interval '1 day')::date
        WHEN 'month' THEN (v.document_date + interval '1 month' - interval '1 day')::date
        ELSE v.document_date
    END
"""


def search(
    conn: Connection,
    *,
    subject_ids: Sequence[UUID],
    query: str,
    document_types: Sequence[str] | None,
    date_from: date | None,
    date_to: date | None,
    limit: int,
) -> list[dict[str, Any]]:
    """The best `limit` passages for a phrase, best first, with how many matched in all.

    A date range keeps a version whose recorded document date's period overlaps it, and never
    removes a version that has no document date: it is neither inside nor outside a range, and
    hiding it without saying so would be a silent loss (the same rule as the timeline's). The order
    is by score, then by where the passage is, then by the hash of the document's bytes (the same on
    every machine), and last by the chunk's id, so that no two passages tie: documents loaded
    together share a `created_at`, and without a last key the database returns passages that tie in
    whatever order its plan meets them, which is not the same data giving the same order.

    Each row also carries `document_created_at` and `content_hash`, the two keys of that order that
    were not otherwise selected. Keyword search ignores them; the keyword half of hybrid retrieval
    needs them to break ties between fused scores in Python (ADR-0025, S5 decision D-05).
    """
    return list(
        conn.execute(
            f"""
            WITH current_runs AS (
                SELECT DISTINCT ON (r.document_version_id)
                       r.id AS run_id, r.document_version_id
                FROM processing_run AS r
                JOIN document_version AS rv ON rv.id = r.document_version_id
                JOIN document AS rd ON rd.id = rv.document_id
                WHERE r.stage = 'chunk' AND r.status = 'succeeded'
                  AND rd.subject_id = ANY(%(subjects)s)
                ORDER BY r.document_version_id, r.finished_at DESC, r.id DESC
            )
            SELECT c.id AS chunk_id, c.text, c.start_offset, c.end_offset,
                   s.id AS segment_id, s.path AS segment_path, s.ordinal AS segment_ordinal,
                   v.id AS version_id, v.version_number, v.original_filename AS file_name,
                   v.document_date, v.document_date_precision,
                   d.id AS document_id, d.document_type,
                   d.created_at AS document_created_at, v.content_hash,
                   ts_rank_cd(c.tsv, websearch_to_tsquery({CONFIG}, %(query)s)) AS score,
                   count(*) OVER () AS total_count
            FROM text_chunk AS c
            JOIN current_runs AS cr ON cr.run_id = c.processing_run_id
            JOIN segment AS s ON s.id = c.segment_id
            JOIN document_version AS v ON v.id = c.document_version_id
            JOIN document AS d ON d.id = v.document_id
            WHERE c.tsv @@ websearch_to_tsquery({CONFIG}, %(query)s)
              AND d.subject_id = ANY(%(subjects)s)
              AND (%(types)s::text[] IS NULL OR d.document_type = ANY(%(types)s::text[]))
              AND (v.document_date IS NULL
                   OR ((%(date_from)s::date IS NULL OR {_PERIOD_END} >= %(date_from)s::date)
                       AND (%(date_to)s::date IS NULL OR v.document_date <= %(date_to)s::date)))
            ORDER BY score DESC, d.created_at, v.version_number, s.ordinal, c.start_offset,
                     v.content_hash, c.id
            LIMIT %(limit)s
            """,  # noqa: S608  (constant configuration and date expression, values are bound parameters)
            {
                "query": query,
                "subjects": list(subject_ids),
                "types": list(document_types) if document_types is not None else None,
                "date_from": date_from,
                "date_to": date_to,
                "limit": limit,
            },
        ).fetchall()
    )


def headlines(
    conn: Connection, chunk_ids: Sequence[UUID], query: str, *, start: str, stop: str
) -> dict[UUID, str]:
    """Each chunk's text with the words that matched wrapped in `start` and `stop`.

    `start` and `stop` are single characters the caller has checked do not occur in these texts, so
    that the marked text can be turned back into ranges of the original (`highlighting.py`).
    """
    if not chunk_ids:
        return {}
    options = f"StartSel={start}, StopSel={stop}, HighlightAll=TRUE"
    rows = conn.execute(
        f"""
        SELECT c.id, ts_headline({CONFIG}, c.text, websearch_to_tsquery({CONFIG}, %s), %s) AS marked
        FROM text_chunk AS c WHERE c.id = ANY(%s)
        """,  # noqa: S608  (constant configuration, everything else is a bound parameter)
        (query, options, list(chunk_ids)),
    ).fetchall()
    return {row["id"]: row["marked"] for row in rows}
