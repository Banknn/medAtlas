"""Passages that tie come back in one order, whatever the plan (ADR-0024, D5).

Documents loaded together share a `created_at` (it is the transaction's time), and every passage in
them can have the same score, version number, segment ordinal, and offset. Nothing in the data then
says which comes first, so without a last key the database may return them in any order, and a
different plan, or another day's physical layout, returns another. The order is by score, then by
where the passage is, then by the hash of the document's bytes (the same on every machine), and
last by the chunk's id, so no two passages tie.
"""

import hashlib
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest

from medatlas.platform.db import Connection
from medatlas.search.repo import passage_search_repo
from tests.db.helpers import (
    new_chunk,
    new_chunk_run,
    new_document,
    new_run,
    new_segment,
    new_subject,
    new_version,
)

LOADED_TOGETHER = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)

# Each plan makes the database join the tables another way, and so meet tied rows in another order.
PLANS = {
    "default": [],
    "no hash join": ["SET enable_hashjoin = off"],
    "nested loops only": ["SET enable_hashjoin = off", "SET enable_mergejoin = off"],
    "merge joins only": ["SET enable_hashjoin = off", "SET enable_nestloop = off"],
}
RESET = ["RESET enable_hashjoin", "RESET enable_mergejoin", "RESET enable_nestloop"]


def _document_with_passage(conn: Connection, subject: UUID, text: str) -> tuple[UUID, str]:
    """A document of the subject, loaded at the shared time, whose one passage is `text`.

    Returns the passage's chunk id and the hash of the document's bytes.
    """
    content = text.encode()
    document = new_document(conn, subject, created_at=LOADED_TOGETHER)
    version = new_version(conn, document, content=content)
    parse = new_run(conn, version, status="succeeded")
    segment = new_segment(conn, version, parse, text=text)
    chunk_run = new_chunk_run(conn, version, parse, status="succeeded")
    chunk = new_chunk(conn, chunk_run, version, parse, segment, text=text)
    return chunk, hashlib.sha256(content).hexdigest()


def _search(conn: Connection, subject: UUID, query: str) -> list[dict[str, Any]]:
    return passage_search_repo.search(
        conn,
        subject_ids=[subject],
        query=query,
        document_types=None,
        date_from=None,
        date_to=None,
        limit=100,
    )


def _under(conn: Connection, plan: str, subject: UUID, query: str) -> list[dict[str, Any]]:
    for statement in PLANS[plan]:
        conn.execute(statement)
    try:
        return _search(conn, subject, query)
    finally:
        for statement in RESET:
            conn.execute(statement)


def _tied(rows: list[dict[str, Any]]) -> bool:
    """Whether every row has the same score, version number, segment ordinal, and offset."""
    keys = {
        (r["score"], r["version_number"], r["segment_ordinal"], r["start_offset"]) for r in rows
    }
    return len(keys) == 1


def test_passages_that_differ_only_in_their_documents_come_back_in_the_order_of_their_hashes(
    conn: Connection,
) -> None:
    subject = new_subject(conn)
    made = [
        _document_with_passage(conn, subject, f"pain {word}")
        for word in ("alpha", "bravo", "charlie", "delta", "echo", "foxtrot")
    ]
    rows = _search(conn, subject, "pain")
    assert len(rows) == 6
    assert _tied(rows), "the test needs passages that tie on every other key"
    by_hash = [chunk for chunk, digest in sorted(made, key=lambda pair: pair[1])]
    assert [row["chunk_id"] for row in rows] == by_hash


def test_passages_that_are_identical_come_back_in_the_order_of_their_ids(conn: Connection) -> None:
    subject = new_subject(conn)
    # The same bytes in six documents: nothing but the chunk's own id tells them apart.
    made = [_document_with_passage(conn, subject, "pain on exertion") for _ in range(6)]
    rows = _search(conn, subject, "pain")
    assert len(rows) == 6
    assert _tied(rows)
    assert [row["chunk_id"] for row in rows] == sorted(chunk for chunk, _ in made)


@pytest.mark.parametrize("plan", sorted(PLANS))
def test_tied_passages_come_back_in_the_same_order_whatever_the_plan(
    conn: Connection, plan: str
) -> None:
    subject = new_subject(conn)
    made = [
        _document_with_passage(conn, subject, f"pain {word}")
        for word in ("alpha", "bravo", "charlie", "delta")
    ]
    made += [_document_with_passage(conn, subject, "pain on exertion") for _ in range(4)]
    expected = [chunk for chunk, _ in sorted(made, key=lambda pair: (pair[1], pair[0]))]

    rows = _under(conn, plan, subject, "pain")

    assert [row["chunk_id"] for row in rows] == expected


def test_the_score_still_comes_before_everything_else(conn: Connection) -> None:
    subject = new_subject(conn)
    # "pain" twice in one passage ranks above once in another. The stronger passage's hash sorts
    # after the weaker one's, so the hash would put it second if it came before the score.
    weak, weak_hash = _document_with_passage(conn, subject, "pain alpha")
    strong, strong_hash = _document_with_passage(conn, subject, "pain pain")
    assert strong_hash > weak_hash
    rows = _search(conn, subject, "pain")
    assert [row["chunk_id"] for row in rows] == [strong, weak]
    assert rows[0]["score"] > rows[1]["score"]
