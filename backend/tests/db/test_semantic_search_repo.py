"""The scan of a semantic search against a real database (ADR-0025 D5, D6, D8; P-16, P-17).

These are tests of the implementation: that a stored vector reads back bit for bit, which embeddings
are in scope, how the keys that order a passage come back, what the coverage counts, and that the
consistent read of M2 keeps one snapshot. They are not the probes T4 (cursor against `stream()`,
text against binary transfer, memory) or T6 (the order of the hexadecimal hash against the SQL
order): nothing here compares one mechanism with another, and nothing is measured.
"""

import math
import struct
from collections.abc import Sequence
from datetime import date
from typing import Any
from uuid import UUID

import pytest
from psycopg import errors

from medatlas.platform.db import Connection, Database
from medatlas.search.repo import semantic_search_repo
from medatlas.search.service.semantic_rank import rank
from medatlas.search.type.embedding import SCAN_BATCH_SIZE
from medatlas.search.type.semantic import Coverage, ScanRow
from tests.db.helpers import new_subject
from tests.db.semantic_helpers import MODEL, add_rechunk, add_version, embed_in_another_session


def scan_all(
    db: Database,
    subject_id: UUID,
    *,
    model: str = MODEL,
    batch_size: int = SCAN_BATCH_SIZE,
    document_types: Sequence[str] | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[list[ScanRow]]:
    with db.transaction() as conn:
        return list(
            semantic_search_repo.scan(
                conn,
                subject_id=subject_id,
                model=model,
                batch_size=batch_size,
                document_types=document_types,
                date_from=date_from,
                date_to=date_to,
            )
        )


def scanned_ids(db: Database, subject_id: UUID, **kwargs: Any) -> set[UUID]:
    return {row.chunk_id for batch in scan_all(db, subject_id, **kwargs) for row in batch}


def coverage_in(
    conn: Connection,
    subject_id: UUID,
    *,
    model: str = MODEL,
    document_types: Sequence[str] | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Coverage:
    return semantic_search_repo.coverage(
        conn,
        subject_id=subject_id,
        model=model,
        document_types=document_types,
        date_from=date_from,
        date_to=date_to,
    )


def coverage_of(db: Database, subject_id: UUID, **kwargs: Any) -> tuple[int, int]:
    with db.transaction() as conn:
        found = coverage_in(conn, subject_id, **kwargs)
    return found.embedded, found.not_embedded


def bits(values: Sequence[float]) -> list[bytes]:
    return [struct.pack(">d", value) for value in values]


# --- a stored vector reads back exactly (D6) ---------------------------------------------------

AWKWARD = [
    0.1,
    1 / 3,
    -2 / 3,
    math.pi,
    -math.e * 1e-50,
    1e-100,
    1.7976931348623157e308,
    -1.7976931348623157e308,
    5e-324,
    2.2250738585072014e-308,
    123456789.12345679,
    0.30000000000000004,
    -0.0,
    1.0,
]


def test_the_floats_of_a_vector_read_back_bit_for_bit(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        added = add_version(conn, subject, vectors=(AWKWARD,))
    ((row,),) = scan_all(db, subject)
    assert row.chunk_id == added.chunk_ids[0]
    assert bits(row.vector) == bits(AWKWARD)  # including the sign of the negative zero


def test_the_rows_come_in_batches_of_at_most_the_batch_size_and_all_arrive(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        added = add_version(
            conn,
            subject,
            texts=tuple(f"passage {n}" for n in range(5)),
            vectors=tuple([float(n + 1), 1.0] for n in range(5)),
        )
    batches = scan_all(db, subject, batch_size=2)
    assert [len(batch) for batch in batches] == [2, 2, 1]
    assert {row.chunk_id for batch in batches for row in batch} == set(added.chunk_ids)
    assert [len(batch) for batch in scan_all(db, subject)] == [5]  # the fixed size is larger


def test_a_scan_with_nothing_in_scope_yields_nothing(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
    assert scan_all(db, subject) == []
    assert coverage_of(db, subject) == (0, 0)


# --- what is in scope (D5) ---------------------------------------------------------------


def test_only_the_subjects_own_passages_are_read(db: Database) -> None:
    with db.transaction() as conn:
        mine, other = new_subject(conn, "SYN-A"), new_subject(conn, "SYN-B")
        wanted = add_version(conn, mine)
        add_version(conn, other)
    assert scanned_ids(db, mine) == set(wanted.chunk_ids)
    assert coverage_of(db, mine) == (1, 0)


def test_only_the_embeddings_of_the_configured_model_are_read(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        ours = add_version(conn, subject)
        theirs = add_version(conn, subject, model="fake-char-pattern@2")
    assert scanned_ids(db, subject) == set(ours.chunk_ids)
    assert scanned_ids(db, subject, model="fake-char-pattern@2") == set(theirs.chunk_ids)
    assert coverage_of(db, subject) == (1, 1)  # the other version has no vector of ours


def test_a_newer_chunk_run_hides_the_older_runs_embeddings(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        older = add_version(conn, subject, texts=("old one", "old two"))
        newer = add_rechunk(conn, older, texts=("fresh text",))  # not embedded
    assert scanned_ids(db, subject) == set()  # the embeddings are of the older run
    assert coverage_of(db, subject) == (0, 1)  # one passage in scope, and it is not embedded
    assert newer.chunk_ids[0] not in scanned_ids(db, subject)


def test_a_newer_chunk_run_that_is_embedded_replaces_the_older_one(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        older = add_version(conn, subject, texts=("old one", "old two"))
        newer = add_rechunk(conn, older, texts=("fresh text",), embed="succeeded")
    assert scanned_ids(db, subject) == set(newer.chunk_ids)
    assert coverage_of(db, subject) == (1, 0)


def test_an_embedding_made_by_a_run_that_did_not_succeed_is_not_read(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        good = add_version(conn, subject)
        add_version(conn, subject, embed="failed")
    assert scanned_ids(db, subject) == set(good.chunk_ids)
    assert coverage_of(db, subject) == (1, 1)


def test_a_chunk_without_an_embedding_is_counted_and_not_scanned(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        embedded = add_version(conn, subject, texts=("one", "two"))
        add_version(conn, subject, texts=("three", "four", "five"), embed=None)
    assert scanned_ids(db, subject) == set(embedded.chunk_ids)
    assert coverage_of(db, subject) == (2, 3)


def test_the_filters_narrow_the_scan_and_the_coverage_the_same_way(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        note = add_version(conn, subject, document_date=("2024-03-04", "day"))
        lab = add_version(
            conn, subject, document_type="lab_report", document_date=("2023-01-01", "year")
        )
        undated = add_version(conn, subject, document_type="letter")
        add_version(
            conn,
            subject,
            document_type="lab_report",
            document_date=("2023-06-01", "month"),
            embed=None,
        )
    assert scanned_ids(db, subject) == {*note.chunk_ids, *lab.chunk_ids, *undated.chunk_ids}
    assert scanned_ids(db, subject, document_types=["lab_report"]) == set(lab.chunk_ids)
    # a range keeps a version whose period overlaps it, and never removes one with no date
    in_2023 = scanned_ids(db, subject, date_from=date(2023, 1, 1), date_to=date(2023, 12, 31))
    assert in_2023 == {*lab.chunk_ids, *undated.chunk_ids}
    assert scanned_ids(db, subject, date_from=date(2024, 1, 1)) == {
        *note.chunk_ids,
        *undated.chunk_ids,
    }
    # the coverage uses the same scope
    assert coverage_of(db, subject, document_types=["lab_report"]) == (1, 1)
    assert coverage_of(db, subject, date_from=date(2024, 1, 1)) == (2, 0)


def test_the_coverage_always_equals_the_rows_the_scan_returns(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        add_version(conn, subject, texts=("a", "b", "c"))
        add_version(conn, subject, texts=("d", "e"), embed=None)
        add_version(conn, subject, texts=("f",), model="fake-char-pattern@2")
    scanned = sum(len(batch) for batch in scan_all(db, subject))
    assert coverage_of(db, subject) == (scanned, 3) == (3, 3)


# --- the keys that order a passage come back as stored ---------------------------------------


def test_the_keys_come_back_as_stored_and_decide_the_order_of_equal_vectors(db: Database) -> None:
    same = [1.0, 0.0]
    with db.transaction() as conn:
        subject = new_subject(conn)
        late = add_version(conn, subject, vectors=(same,), document_created=3, content=b"late")
        first = add_version(
            conn,
            subject,
            texts=("alpha beta", "gamma delta"),
            vectors=(same, same),
            document_created=1,
            one_segment=True,
            content=b"early-1",
        )
        second = add_version(
            conn,
            subject,
            document_id=first.document_id,
            number=2,
            vectors=(same,),
            content=b"early-2",
        )
    rows = [row for batch in scan_all(db, subject) for row in batch]
    by_chunk = {row.chunk_id: row for row in rows}
    assert len(by_chunk) == 4
    assert by_chunk[first.chunk_ids[0]].start_offset == 0
    assert by_chunk[first.chunk_ids[1]].start_offset == len("alpha beta") + 1
    assert by_chunk[second.chunk_ids[0]].version_number == 2
    assert by_chunk[first.chunk_ids[0]].created_at < by_chunk[late.chunk_ids[0]].created_at
    ranked = rank([1.0, 0.0], [rows])
    assert [passage.chunk_id for passage in ranked] == [
        first.chunk_ids[0],  # the earliest document, version 1, offset 0
        first.chunk_ids[1],  # the same segment, a later offset
        second.chunk_ids[0],  # the same document, version 2
        late.chunk_ids[0],  # a later document
    ]
    assert {passage.similarity for passage in ranked} == {1.0}


def test_the_order_does_not_depend_on_the_batch_size_of_the_stored_rows(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        add_version(
            conn,
            subject,
            texts=tuple(f"passage {n}" for n in range(7)),
            vectors=tuple([float(n % 3 + 1), float(n % 2)] for n in range(7)),
        )
    baseline = rank([1.0, 0.5], scan_all(db, subject))
    for size in (1, 2, 3, 7, 100):
        assert rank([1.0, 0.5], scan_all(db, subject, batch_size=size)) == baseline


def test_a_content_hash_comes_back_as_the_hexadecimal_text_that_was_stored(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        added = add_version(conn, subject, content=b"hash me")
        stored = conn.execute(
            "SELECT content_hash FROM document_version WHERE id = %s", (added.version_id,)
        ).fetchone()
    ((row,),) = scan_all(db, subject)
    assert stored is not None
    assert row.content_hash == stored["content_hash"]
    assert len(row.content_hash) == 64


# --- the fields of the winners ---------------------------------------------------------------


def test_the_winners_fields_are_the_stored_ones(db: Database) -> None:
    text = "chest pain on exertion"
    with db.transaction() as conn:
        subject = new_subject(conn)
        added = add_version(conn, subject, texts=(text,), document_date=("2024-03-04", "day"))
    with db.transaction() as conn:
        found = semantic_search_repo.passages(conn, [added.chunk_ids[0], added.chunk_ids[0]])
        nothing = semantic_search_repo.passages(conn, [])
    assert nothing == {}
    row = found[added.chunk_ids[0]]
    assert row["text"] == text
    assert (row["start_offset"], row["end_offset"]) == (0, len(text))
    assert (row["segment_path"], row["segment_ordinal"]) == ("p1", 1)
    assert (row["version_id"], row["document_id"]) == (added.version_id, added.document_id)
    assert (row["version_number"], row["file_name"], row["document_type"]) == (
        1,
        "note.txt",
        "note",
    )
    assert str(row["document_date"]) == "2024-03-04"
    assert row["document_date_precision"] == "day"


# --- the consistent read (P-17 = M2) ---------------------------------------------------------


def test_the_statement_is_the_one_the_owner_decided() -> None:
    assert (
        semantic_search_repo.CONSISTENT_READ
        == "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
    )


def test_a_consistent_read_keeps_one_snapshot_while_another_session_commits(
    db: Database, writable_database_url: str
) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        add_version(conn, subject, texts=("one",))
        waiting = add_version(conn, subject, texts=("two",), embed=None)
    with db.transaction() as conn:
        semantic_search_repo.begin_consistent_read(conn)
        before = coverage_in(conn, subject)
        embed_in_another_session(
            writable_database_url, waiting.version_id, waiting.chunk_run_id, waiting.chunk_ids[0]
        )
        inside = coverage_in(conn, subject)
        scanned = sum(
            len(batch)
            for batch in semantic_search_repo.scan(
                conn,
                subject_id=subject,
                model=MODEL,
                document_types=None,
                date_from=None,
                date_to=None,
            )
        )
    assert (before.embedded, before.not_embedded) == (1, 1)
    assert (inside.embedded, inside.not_embedded) == (1, 1)  # the same snapshot
    assert scanned == 1
    assert coverage_of(db, subject) == (2, 0)  # a new read sees the commit


def test_without_the_statement_the_same_transaction_sees_the_commit(
    db: Database, writable_database_url: str
) -> None:
    """The default level, which is why D8 rejects it: the second read differs from the first."""
    with db.transaction() as conn:
        subject = new_subject(conn)
        waiting = add_version(conn, subject, texts=("two",), embed=None)
    with db.transaction() as conn:
        before = coverage_in(conn, subject)
        embed_in_another_session(
            writable_database_url, waiting.version_id, waiting.chunk_run_id, waiting.chunk_ids[0]
        )
        inside = coverage_in(conn, subject)
    assert (before.embedded, before.not_embedded) == (0, 1)
    assert (inside.embedded, inside.not_embedded) == (1, 0)


def test_a_consistent_read_refuses_a_write(db: Database) -> None:
    def write() -> None:
        with db.transaction() as conn:
            semantic_search_repo.begin_consistent_read(conn)
            new_subject(conn, "SYN-WRITE")

    with pytest.raises(errors.ReadOnlySqlTransaction):
        write()
    with db.transaction() as conn:  # and nothing was written
        count = conn.execute("SELECT count(*) AS n FROM subject").fetchone()
    assert count is not None
    assert count["n"] == 0


def test_the_statement_must_be_the_first_of_its_transaction(db: Database) -> None:
    def late() -> None:
        with db.transaction() as conn:
            conn.execute("SELECT 1")
            semantic_search_repo.begin_consistent_read(conn)

    with pytest.raises(errors.ActiveSqlTransaction):
        late()


def test_a_consistent_read_leaves_nothing_on_the_pooled_connection(
    writable_database_url: str,
) -> None:
    pool_of_one = Database(writable_database_url, max_size=1)
    pool_of_one.open()
    try:
        with pool_of_one.transaction() as conn:
            semantic_search_repo.begin_consistent_read(conn)
            inside = conn.execute("SHOW transaction_isolation").fetchone()
            assert inside is not None
            assert inside["transaction_isolation"] == "repeatable read"
        with pool_of_one.transaction() as conn:  # the same connection, used again
            level = conn.execute("SHOW transaction_isolation").fetchone()
            read_only = conn.execute("SHOW transaction_read_only").fetchone()
        assert level is not None
        assert read_only is not None
        assert level["transaction_isolation"] == "read committed"
        assert read_only["transaction_read_only"] == "off"
    finally:
        pool_of_one.close()
