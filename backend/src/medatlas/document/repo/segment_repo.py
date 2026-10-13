"""SQL for the segment table. Persistence only.

Segments are written once, all together, by the parse run that produced them, and never changed.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID, uuid4

from medatlas.document.type.segment import ParsedSegment, Segment
from medatlas.platform.db import Connection

_COLUMNS = "id, document_version_id, parse_run_id, kind, ordinal, path, parent_id, text"


def _to_segment(row: dict[str, Any]) -> Segment:
    return Segment(
        id=row["id"],
        document_version_id=row["document_version_id"],
        parse_run_id=row["parse_run_id"],
        kind=row["kind"],
        ordinal=row["ordinal"],
        path=row["path"],
        parent_id=row["parent_id"],
        text=row["text"],
    )


def insert_all(
    conn: Connection,
    *,
    document_version_id: UUID,
    parse_run_id: UUID,
    segments: Sequence[ParsedSegment],
) -> None:
    """Store a parse's segments. Parents come before their children, so each parent exists first."""
    ids = {segment.ordinal: uuid4() for segment in segments}
    rows = [
        (
            ids[segment.ordinal],
            document_version_id,
            parse_run_id,
            segment.kind,
            segment.ordinal,
            segment.path,
            ids[segment.parent_ordinal] if segment.parent_ordinal is not None else None,
            segment.text,
        )
        for segment in segments
    ]
    with conn.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO segment
                (id, document_version_id, parse_run_id, kind, ordinal, path, parent_id, text)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            rows,
        )


def list_page(
    conn: Connection, *, parse_run_id: UUID, after_ordinal: int, limit: int
) -> list[Segment]:
    """Segments of one parse in reading order, starting after `after_ordinal`."""
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM segment WHERE parse_run_id = %s AND ordinal > %s "  # noqa: S608  (constant column list, no user input)
        "ORDER BY ordinal LIMIT %s",
        (parse_run_id, after_ordinal, limit),
    ).fetchall()
    return [_to_segment(row) for row in rows]
