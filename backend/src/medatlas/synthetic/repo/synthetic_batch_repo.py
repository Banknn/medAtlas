"""SQL for the synthetic_batch table. Persistence only."""

from typing import Any
from uuid import UUID

from medatlas.platform.db import Connection
from medatlas.platform.pagination import PageCursor
from medatlas.synthetic.type.generator import GenerationParameters
from medatlas.synthetic.type.synthetic import BatchSummary, SyntheticBatch

_COLUMNS = (
    "b.id, b.label, b.source, b.purpose, b.created_at, b.generator, b.generator_version, b.seed, "
    "b.subject_count, b.documents_per_subject, b.noise_level, b.dataset_hash"
)
# How much of a batch exists: a read-only count of rows that `subject` and `document` own, named
# here as ARCHITECTURE section 3.3 asks.
_COUNTS = """
    (SELECT count(*) FROM subject AS s WHERE s.synthetic_batch_id = b.id) AS subjects,
    (SELECT count(*) FROM document AS d WHERE d.synthetic_batch_id = b.id) AS documents
"""


def _to_batch(row: dict[str, Any]) -> SyntheticBatch:
    return SyntheticBatch(
        id=row["id"],
        label=row["label"],
        source=row["source"],
        purpose=row["purpose"],
        created_at=row["created_at"],
        generator=row["generator"],
        generator_version=row["generator_version"],
        seed=row["seed"],
        subject_count=row["subject_count"],
        documents_per_subject=row["documents_per_subject"],
        noise_level=row["noise_level"],
        dataset_hash=row["dataset_hash"],
    )


def _to_summary(row: dict[str, Any]) -> BatchSummary:
    return BatchSummary(
        batch=_to_batch(row), subjects=int(row["subjects"]), documents=int(row["documents"])
    )


def insert(conn: Connection, *, label: str, source: str) -> SyntheticBatch:
    """A hand-authored batch (the checked-in fixtures)."""
    row = conn.execute(
        "INSERT INTO synthetic_batch (label, source) VALUES (%s, %s) RETURNING id",
        (label, source),
    ).fetchone()
    assert row is not None  # noqa: S101  (the statement always yields a row)
    found = get(conn, row["id"])
    assert found is not None  # noqa: S101  (it was just inserted)
    return found.batch


def insert_generated(
    conn: Connection,
    parameters: GenerationParameters,
    *,
    generator: str,
    generator_version: int,
    dataset_hash: str,
) -> SyntheticBatch | None:
    """The new batch, or None when a batch with this label or these parameters exists.

    That is a request made twice at once: PostgreSQL may meet either uniqueness first, and both
    name the same batch."""
    row = conn.execute(
        """
        INSERT INTO synthetic_batch
            (label, source, purpose, generator, generator_version, seed, subject_count,
             documents_per_subject, noise_level, dataset_hash)
        VALUES (%s, 'generated', %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT DO NOTHING
        RETURNING id
        """,
        (
            parameters.label,
            parameters.purpose,
            generator,
            generator_version,
            parameters.seed,
            parameters.subjects,
            parameters.documents_per_subject,
            parameters.noise_level,
            dataset_hash,
        ),
    ).fetchone()
    if row is None:
        return None
    found = get(conn, row["id"])
    assert found is not None  # noqa: S101  (it was just inserted)
    return found.batch


def lock(conn: Connection, batch_id: UUID) -> None:
    """Hold the batch's row until the transaction ends, so two loads of it queue up."""
    conn.execute("SELECT 1 FROM synthetic_batch WHERE id = %s FOR UPDATE", (batch_id,))


def get(conn: Connection, batch_id: UUID) -> BatchSummary | None:
    row = conn.execute(
        f"SELECT {_COLUMNS}, {_COUNTS} FROM synthetic_batch AS b WHERE b.id = %s",  # noqa: S608  (constant column lists, no user input)
        (batch_id,),
    ).fetchone()
    return _to_summary(row) if row else None


def get_by_label(conn: Connection, label: str) -> BatchSummary | None:
    row = conn.execute(
        f"SELECT {_COLUMNS}, {_COUNTS} FROM synthetic_batch AS b WHERE b.label = %s",  # noqa: S608  (constant column lists, no user input)
        (label,),
    ).fetchone()
    return _to_summary(row) if row else None


def list_page(conn: Connection, limit: int, after: PageCursor | None) -> list[BatchSummary]:
    """Newest first. Fetches `limit + 1` rows so the caller can tell whether another page exists."""
    if after is None:
        rows = conn.execute(
            f"""
            SELECT {_COLUMNS}, {_COUNTS} FROM synthetic_batch AS b
            ORDER BY b.created_at DESC, b.id DESC LIMIT %s
            """,  # noqa: S608  (constant column lists, no user input)
            (limit + 1,),
        ).fetchall()
    else:
        rows = conn.execute(
            f"""
            SELECT {_COLUMNS}, {_COUNTS} FROM synthetic_batch AS b
            WHERE (b.created_at, b.id) < (%s, %s)
            ORDER BY b.created_at DESC, b.id DESC LIMIT %s
            """,  # noqa: S608  (constant column lists, no user input)
            (after.created_at, after.id, limit + 1),
        ).fetchall()
    return [_to_summary(row) for row in rows]
