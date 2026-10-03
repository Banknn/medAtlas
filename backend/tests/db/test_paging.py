"""Keyset paging must neither skip nor repeat rows, even when many rows share a timestamp."""

from uuid import UUID

from medatlas.document.repo import document_repo
from medatlas.platform.db import Connection
from medatlas.platform.pagination import PageCursor
from medatlas.subject.repo import subject_repo
from tests.db.helpers import new_document, new_subject, new_version


def _in_one_transaction(conn: Connection, count: int) -> None:
    """Rows inserted in one transaction share `now()`, so only the id breaks ties."""
    with conn.transaction():
        for index in range(count):
            new_subject(conn, f"SYN-{index}")


def test_subject_paging_visits_every_row_exactly_once_despite_equal_timestamps(
    conn: Connection,
) -> None:
    _in_one_transaction(conn, 7)
    seen: list[UUID] = []
    after = None
    for _ in range(10):  # a bound, so a paging bug fails the test instead of looping forever
        rows = subject_repo.list_page(conn, 3, after)
        page = rows[:3]
        seen.extend(subject.id for subject in page)
        if len(rows) <= 3:
            break
        after = PageCursor(created_at=page[-1].created_at, id=page[-1].id)
    assert len(seen) == 7
    assert len(set(seen)) == 7


def test_subjects_are_listed_newest_first(conn: Connection) -> None:
    first = new_subject(conn, "SYN-OLD")
    second = new_subject(conn, "SYN-NEW")
    assert [s.id for s in subject_repo.list_page(conn, 10, None)] == [second, first]


def test_document_paging_and_filters(conn: Connection) -> None:
    subject_id = new_subject(conn)
    other_subject_id = new_subject(conn, "SYN-OTHER")
    with conn.transaction():
        for index in range(5):
            document_id = new_document(conn, subject_id if index % 2 == 0 else None)
            new_version(conn, document_id, content=f"doc {index}".encode())
    new_version(conn, new_document(conn, other_subject_id), content=b"another subject")

    everything = document_repo.list_page(
        conn, limit=50, after=None, subject_id=None, subject_state=None
    )
    assert len(everything) == 6

    mine = document_repo.list_page(
        conn, limit=50, after=None, subject_id=subject_id, subject_state=None
    )
    assert len(mine) == 3
    assert {d.subject_id for d in mine} == {subject_id}

    unassigned = document_repo.list_page(
        conn, limit=50, after=None, subject_id=None, subject_state="unassigned"
    )
    assert len(unassigned) == 2
    assert {d.subject_state for d in unassigned} == {"unassigned"}

    # Paging through the unfiltered list one row at a time visits each document once.
    seen: list[UUID] = []
    after = None
    for _ in range(10):
        rows = document_repo.list_page(
            conn, limit=1, after=after, subject_id=None, subject_state=None
        )
        seen.extend(d.id for d in rows[:1])
        if len(rows) <= 1:
            break
        after = PageCursor(created_at=rows[0].created_at, id=rows[0].id)
    assert len(seen) == len(set(seen)) == 6


def test_a_listed_document_carries_its_latest_version_and_version_count(conn: Connection) -> None:
    document_id = new_document(conn)
    new_version(conn, document_id, number=1, content=b"first")
    second = new_version(conn, document_id, number=2, content=b"second", original_filename="v2.txt")
    document = document_repo.get(conn, document_id)
    assert document is not None
    assert document.version_count == 2
    assert document.latest_version.id == second
    assert document.latest_version.original_filename == "v2.txt"
