"""SQL for the synthetic_batch table. Persistence only."""

from typing import Any

from medatlas.platform.db import Connection
from medatlas.synthetic.type.synthetic import SyntheticBatch

_COLUMNS = "id, label, source, created_at"


def _to_batch(row: dict[str, Any]) -> SyntheticBatch:
    return SyntheticBatch(
        id=row["id"], label=row["label"], source=row["source"], created_at=row["created_at"]
    )


def insert(conn: Connection, *, label: str, source: str) -> SyntheticBatch:
    row = conn.execute(
        f"INSERT INTO synthetic_batch (label, source) VALUES (%s, %s) RETURNING {_COLUMNS}",  # noqa: S608  (constant column list, no user input)
        (label, source),
    ).fetchone()
    assert row is not None  # noqa: S101  (the statement always yields a row)
    return _to_batch(row)


def get_by_label(conn: Connection, label: str) -> SyntheticBatch | None:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM synthetic_batch WHERE label = %s",  # noqa: S608  (constant column list, no user input)
        (label,),
    ).fetchone()
    return _to_batch(row) if row else None
