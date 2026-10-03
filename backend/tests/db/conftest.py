"""Database test fixtures: a connection to a private, freshly migrated database."""

from collections.abc import Iterator

import psycopg
import pytest
from psycopg.rows import DictRow, dict_row


@pytest.fixture
def conn(writable_database_url: str) -> Iterator[psycopg.Connection[DictRow]]:
    """Autocommit, so a statement the database rejects does not poison the next one."""
    with psycopg.connect(
        writable_database_url, autocommit=True, row_factory=dict_row
    ) as connection:
        yield connection
