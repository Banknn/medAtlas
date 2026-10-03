"""PostgreSQL access: one connection pool, with transactions opened by services.

Repositories receive a ``Connection`` and run plain SQL on it. They never open transactions.
Rows come back as dicts (``dict_row``), so SQL column names are visible at the call site.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

Connection = psycopg.Connection[DictRow]


class Database:
    """A lazily opened connection pool. Construction never connects."""

    def __init__(
        self,
        url: str,
        *,
        max_size: int = 10,
        connect_timeout_seconds: int = 3,
    ) -> None:
        kwargs: dict[str, Any] = {
            "row_factory": dict_row,
            "connect_timeout": connect_timeout_seconds,
            # Instants are UTC everywhere (docs/ARCHITECTURE.md section 4). Without this, timestamps
            # come back in the database server's local time zone.
            "options": "-c timezone=UTC",
        }
        self._pool: ConnectionPool[Connection] = ConnectionPool(
            url,
            min_size=1,
            max_size=max_size,
            kwargs=kwargs,
            open=False,
            timeout=connect_timeout_seconds,
            name="medatlas",
        )
        self._connect_timeout_seconds = connect_timeout_seconds

    def open(self) -> None:
        """Start the pool without waiting. An unreachable database is reported by health checks."""
        self._pool.open(wait=False)

    def close(self) -> None:
        self._pool.close()

    @contextmanager
    def transaction(self) -> Iterator[Connection]:
        """Yield a connection inside a transaction: commit on success, roll back on error.

        Services call this. A workflow that spans modules uses one transaction opened by the caller.
        """
        with (
            self._pool.connection(timeout=self._connect_timeout_seconds) as conn,
            conn.transaction(),
        ):
            yield conn
