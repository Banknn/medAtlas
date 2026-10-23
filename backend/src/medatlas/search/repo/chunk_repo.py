"""SQL for the text_chunk table: writing the chunks of one run. Persistence only."""

from collections.abc import Sequence
from uuid import UUID

from medatlas.platform.db import Connection
from medatlas.search.type.chunking import ChunkRow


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
