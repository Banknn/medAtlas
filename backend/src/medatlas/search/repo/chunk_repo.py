"""SQL for the text_chunk table: writing the chunks of one run. Persistence only."""

from collections.abc import Sequence
from uuid import UUID

from medatlas.platform.db import Connection
from medatlas.search.type.chunking import ChunkRow
from medatlas.search.type.embedding import ChunkText


def insert_all(
    conn: Connection,
    *,
    run_id: UUID,
    version_id: UUID,
    parse_run_id: UUID,
    rows: Sequence[ChunkRow],
) -> None:
    """Store the chunks of one `chunk` run. The database checks that each is its segment's text."""
    if not rows:
        return
    with conn.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO text_chunk
                (processing_run_id, document_version_id, parse_run_id, segment_id,
                 start_offset, end_offset, text)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (run_id, version_id, parse_run_id, row.segment_id, row.start, row.end, row.text)
                for row in rows
            ],
        )


def list_texts(conn: Connection, run_id: UUID) -> list[ChunkText]:
    """The chunks of one `chunk` run with their text, in reading order (the segment's place in the
    parse, then the offset), so that the same run is always embedded in the same batches."""
    rows = conn.execute(
        """
        SELECT c.id, c.text FROM text_chunk AS c JOIN segment AS s ON s.id = c.segment_id
        WHERE c.processing_run_id = %s
        ORDER BY s.ordinal, c.start_offset, c.id
        """,
        (run_id,),
    ).fetchall()
    return [ChunkText(id=row["id"], text=row["text"]) for row in rows]
