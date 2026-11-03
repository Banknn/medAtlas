"""SQL for the embedding table: writing the vectors of one embed run. Persistence only."""

from collections.abc import Sequence
from uuid import UUID

from medatlas.platform.db import Connection
from medatlas.search.type.embedding import EmbeddingRow


def insert_all(
    conn: Connection,
    *,
    run_id: UUID,
    chunk_run_id: UUID,
    model: str,
    rows: Sequence[EmbeddingRow],
) -> None:
    """Store the vectors of one `embed` run, one row per chunk.

    The database checks that the run is an embed run of this model and that its parent is the
    chunk run each chunk belongs to, and that each vector has the shape the rules require. The
    dimension of a row is the length of its vector, which the stage has already checked.
    """
    if not rows:
        return
    with conn.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO embedding
                (text_chunk_id, chunk_run_id, processing_run_id, model, dimension, vector)
            VALUES (%s, %s, %s, %s, %s, %s::double precision[])
            """,
            [
                (row.text_chunk_id, chunk_run_id, run_id, model, len(row.vector), list(row.vector))
                for row in rows
            ],
        )
