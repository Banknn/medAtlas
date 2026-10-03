"""Shared fixtures. Database tests run against a real PostgreSQL (no mocks), in throwaway databases.

Set MEDATLAS_TEST_ADMIN_URL to a PostgreSQL URL that may create databases. The default matches the
project-local cluster started by ``make db-start``.
"""

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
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


def _database_name(url: str) -> str:
    return urlsplit(url).path.lstrip("/")


@contextmanager
def temporary_database(template: str | None = None) -> Iterator[str]:
    """Create a uniquely named database (empty, or a copy of `template`); drop it afterwards.

    Yields its URL. A template database must have no open connections while it is copied.
    """
    name = f"medatlas_test_{uuid.uuid4().hex[:12]}"
    create = sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name))
    if template is not None:
        create = sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
            sql.Identifier(name), sql.Identifier(template)
        )
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
        admin.execute(create)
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


@pytest.fixture(scope="session")
def migrated_template_name() -> Iterator[str]:
    """The name of a migrated database that is only ever copied, never connected to by tests."""
    with temporary_database() as url:
        migrations.apply_pending(url)
        yield _database_name(url)


@pytest.fixture
def writable_database_url(migrated_template_name: str) -> Iterator[str]:
    """A private, freshly migrated database for one test that writes data (a quick copy)."""
    with temporary_database(template=migrated_template_name) as url:
        yield url


@pytest.fixture
def settings(migrated_database_url: str, tmp_path: Path) -> Settings:
    return Settings(
        database_url=migrated_database_url,
        environment="test",
        log_level="INFO",
        storage_dir=tmp_path / "storage",
    )


@pytest.fixture
def writable_settings(writable_database_url: str, tmp_path: Path) -> Settings:
    """Settings for a test that writes: its own database and its own storage directory."""
    return Settings(
        database_url=writable_database_url,
        environment="test",
        log_level="INFO",
        storage_dir=tmp_path / "storage",
    )
