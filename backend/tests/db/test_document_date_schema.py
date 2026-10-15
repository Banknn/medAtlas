"""The database refuses a document date that breaks the rules of migration 0013 (ADR-0017).

Each test inserts a valid version with the helpers and breaks exactly one rule.
"""

import pytest
from psycopg import errors

from medatlas.platform.db import Connection
from tests.db.helpers import new_document, new_version


def test_a_version_may_have_no_document_date(conn: Connection) -> None:
    version_id = new_version(conn, new_document(conn))
    row = conn.execute(
        "SELECT document_date, document_date_precision FROM document_version WHERE id = %s",
        (version_id,),
    ).fetchone()
    assert row == {"document_date": None, "document_date_precision": None}


def test_a_document_date_and_its_precision_come_together(conn: Connection) -> None:
    document_id = new_document(conn)
    with pytest.raises(errors.CheckViolation):
        new_version(conn, document_id, document_date="2024-03-04")
    with pytest.raises(errors.CheckViolation):
        new_version(conn, document_id, number=2, document_date_precision="day", content=b"b")


@pytest.mark.parametrize(
    ("value", "precision"),
    [("2024-01-01", "year"), ("2024-03-01", "month"), ("2024-03-15", "day"), ("2024-01-01", "day")],
)
def test_a_document_date_is_the_start_of_the_period_its_precision_names(
    conn: Connection, value: str, precision: str
) -> None:
    assert new_version(
        conn, new_document(conn), document_date=value, document_date_precision=precision
    )


@pytest.mark.parametrize(
    ("value", "precision"),
    [("2024-03-01", "year"), ("2024-01-15", "year"), ("2024-03-15", "month")],
)
def test_a_document_date_cannot_pretend_to_more_precision_than_it_has(
    conn: Connection, value: str, precision: str
) -> None:
    with pytest.raises(errors.CheckViolation):
        new_version(
            conn, new_document(conn), document_date=value, document_date_precision=precision
        )


def test_a_document_date_precision_must_be_a_known_one(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_version(
            conn, new_document(conn), document_date="2024-01-01", document_date_precision="decade"
        )


def test_a_date_cannot_be_added_to_a_version_afterwards(conn: Connection) -> None:
    """A version is immutable: one recorded without a date keeps none; a date never changes."""
    undated = new_version(conn, new_document(conn))
    dated = new_version(
        conn,
        new_document(conn),
        content=b"other",
        document_date="2024-03-04",
        document_date_precision="day",
    )
    for version_id in (undated, dated):
        with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
            conn.execute(
                "UPDATE document_version SET document_date = '2020-01-01', "
                "document_date_precision = 'day' WHERE id = %s",
                (version_id,),
            )
