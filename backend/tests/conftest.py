"""Shared fixtures. Database tests run against a real PostgreSQL (no mocks), in throwaway databases.

Set MEDATLAS_TEST_ADMIN_URL to a PostgreSQL URL that may create databases. The default matches the
project-local cluster started by ``make db-start``.
"""

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
from psycopg import sql

from medatlas.platform import migrations
from medatlas.platform.config import Settings

ADMIN_URL = os.environ.get(
    "MEDATLAS_TEST_ADMIN_URL", "postgresql://medatlas:medatlas@127.0.0.1:54329/postgres"
)


def _with_database(url: str, name: str) -> str:
    parts = urlsplit(url)
    return urlunsplit(parts._replace(path=f"/{name}"))


@contextmanager
def temporary_database() -> Iterator[str]:
    """Create an empty, uniquely named database; drop it afterwards. Yields its URL."""
    name = f"medatlas_test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        yield _with_database(ADMIN_URL, name)
    finally:
        with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )


@pytest.fixture
def empty_database_url() -> Iterator[str]:
    """A reachable database with nothing in it (no migrations applied)."""
    with temporary_database() as url:
        yield url


@pytest.fixture(scope="session")
def migrated_database_url() -> Iterator[str]:
    """One database with all migrations applied, shared by read-only tests in the session."""
    with temporary_database() as url:
        migrations.apply_pending(url)
        yield url


@pytest.fixture
def settings(migrated_database_url: str) -> Settings:
    return Settings(database_url=migrated_database_url, environment="test", log_level="INFO")
