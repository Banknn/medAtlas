from collections.abc import Iterator

import psycopg
import pytest

from medatlas.platform.db import Database


@pytest.fixture
def db(empty_database_url: str) -> Iterator[Database]:
    database = Database(empty_database_url, max_size=2)
    database.open()
    with database.transaction() as conn:
        conn.execute("CREATE TABLE probe (id integer PRIMARY KEY)")
    yield database
    database.close()


def _ids(db: Database) -> list[int]:
    with db.transaction() as conn:
        return [row["id"] for row in conn.execute("SELECT id FROM probe ORDER BY id").fetchall()]


def test_transaction_commits_on_success(db: Database) -> None:
    with db.transaction() as conn:
        conn.execute("INSERT INTO probe VALUES (1)")
    assert _ids(db) == [1]


def _insert_then_fail(db: Database) -> None:
    with db.transaction() as conn:
        conn.execute("INSERT INTO probe VALUES (1)")
        raise RuntimeError("abort")


def test_transaction_rolls_back_on_error(db: Database) -> None:
    with pytest.raises(RuntimeError):
        _insert_then_fail(db)
    assert _ids(db) == []


def test_constraints_are_enforced_by_the_database(db: Database) -> None:
    with db.transaction() as conn:
        conn.execute("INSERT INTO probe VALUES (1)")
    with pytest.raises(psycopg.errors.UniqueViolation), db.transaction() as conn:
        conn.execute("INSERT INTO probe VALUES (1)")


def test_connections_use_utc_whatever_the_database_server_is_set_to(db: Database) -> None:
    with db.transaction() as conn:
        row = conn.execute("SHOW TimeZone").fetchone()
        instant = conn.execute("SELECT now() AS instant").fetchone()
    assert row == {"TimeZone": "UTC"}
    assert instant is not None
    assert instant["instant"].utcoffset().total_seconds() == 0
