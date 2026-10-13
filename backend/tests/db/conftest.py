"""Database test fixtures: a connection to a private, freshly migrated database."""

from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from psycopg.rows import DictRow, dict_row

from medatlas.document.client.blob_store import BlobStore
from medatlas.platform.db import Database


@pytest.fixture
def conn(writable_database_url: str) -> Iterator[psycopg.Connection[DictRow]]:
    """Autocommit, so a statement the database rejects does not poison the next one."""
    with psycopg.connect(
        writable_database_url, autocommit=True, row_factory=dict_row
    ) as connection:
        yield connection


@pytest.fixture
def db(writable_database_url: str) -> Iterator[Database]:
    """The application's own database access, on a private freshly migrated database."""
    database = Database(writable_database_url, max_size=8)
    database.open()
    yield database
    database.close()


@pytest.fixture
def storage_dir(tmp_path: Path) -> Path:
    return tmp_path / "storage"


@pytest.fixture
def store(storage_dir: Path) -> BlobStore:
    return BlobStore(storage_dir)
