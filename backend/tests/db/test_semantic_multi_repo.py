"""The scan and the coverage across subjects, against a real database (ADR-0025 D9; record 6.38).

`semantic_multi_repo` is the one-subject SQL with its subject test applied to a list, for the
retrieval evaluation. These tests compare it with the one-subject repository on the same data: that
a list of one subject returns what the one-subject scan returns (the parity property), that a list
of several returns the union, that a subject not named is absent, that the scope is each version's
latest succeeded chunk run and the configured model's succeeded embeddings, and that the coverage
and the scan are one population. Nothing is measured and no vector is compared with a phrase.
"""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

import pytest

from medatlas.platform.db import Database
from medatlas.search.repo import semantic_multi_repo, semantic_search_repo
from medatlas.search.type.semantic import Coverage, ScanRow
from tests.db.helpers import new_subject
from tests.db.semantic_helpers import MODEL, add_rechunk, add_version

Row = tuple[UUID, tuple[float, ...], datetime, int, int, int, str]


def _rows(batches: Sequence[Sequence[ScanRow]]) -> list[Row]:
    """The scanned rows with their vectors as tuples, in a fixed order (the scan has none)."""
    found = [
        (
            row.chunk_id,
            tuple(row.vector),
            row.created_at,
            row.version_number,
            row.segment_ordinal,
            row.start_offset,
            row.content_hash,
        )
        for batch in batches
        for row in batch
    ]
    return sorted(found, key=lambda row: row[0])


def one_subject_rows(db: Database, subject: UUID, model: str = MODEL) -> list[Row]:
    with db.transaction() as conn:
        return _rows(
            list(
                semantic_search_repo.scan(
                    conn,
                    subject_id=subject,
                    model=model,
                    document_types=None,
                    date_from=None,
                    date_to=None,
                )
            )
        )


def many_rows(db: Database, subjects: Sequence[UUID], model: str = MODEL) -> list[Row]:
    with db.transaction() as conn:
        return _rows(
            list(
                semantic_multi_repo.scan_subjects(
                    conn,
                    subject_ids=subjects,
                    model=model,
                    document_types=None,
                    date_from=None,
                    date_to=None,
                )
            )
        )


def coverages(db: Database, subjects: Sequence[UUID]) -> tuple[list[Coverage], Coverage]:
    """The one-subject coverage of each subject, and the coverage of the list of all of them."""
    with db.transaction() as conn:
        singles = [
            semantic_search_repo.coverage(
                conn,
                subject_id=subject,
                model=MODEL,
                document_types=None,
                date_from=None,
                date_to=None,
            )
            for subject in subjects
        ]
        whole = semantic_multi_repo.coverage_subjects(
            conn,
            subject_ids=subjects,
            model=MODEL,
            document_types=None,
            date_from=None,
            date_to=None,
        )
    return singles, whole


@pytest.fixture
def three(db: Database) -> list[UUID]:
    """Three subjects: two embedded documents each, created on different days, and one document
    that nothing has embedded yet in the first."""
    subjects: list[UUID] = []
    with db.transaction() as conn:
        for index in range(3):
            subject = new_subject(conn)
            subjects.append(subject)
            add_version(
                conn,
                subject,
                texts=(f"s{index} first", f"s{index} second"),
                document_created=index * 2,
            )
            add_version(
                conn,
                subject,
                texts=(f"s{index} third",),
                vectors=([0.5, 0.5, float(index)],),
                document_created=index * 2 + 1,
            )
        add_version(conn, subjects[0], texts=("s0 waiting",), embed=None, document_created=9)
    return subjects


def test_a_list_of_one_subject_returns_what_the_one_subject_scan_returns(
    db: Database, three: list[UUID]
) -> None:
    """The parity property: every subject, alone, in both."""
    for subject in three:
        alone = one_subject_rows(db, subject)
        assert len(alone) >= 3
        assert many_rows(db, [subject]) == alone


@pytest.mark.parametrize("count", [2, 3])
def test_a_list_of_several_subjects_returns_the_union_of_their_one_subject_scans(
    db: Database, three: list[UUID], count: int
) -> None:
    named = three[:count]
    union = sorted(
        (row for subject in named for row in one_subject_rows(db, subject)), key=lambda row: row[0]
    )
    assert many_rows(db, named) == union


def test_a_subject_that_is_not_named_has_no_passage_in_the_scan(
    db: Database, three: list[UUID]
) -> None:
    others = {row[0] for subject in three[1:] for row in one_subject_rows(db, subject)}
    named = {row[0] for row in many_rows(db, three[:1])}
    assert others
    assert named
    assert not others & named


def test_only_each_versions_latest_succeeded_chunk_run_is_in_scope(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        first = add_version(conn, subject, texts=("old one", "old two"))
        again = add_rechunk(conn, first, texts=("new one",), embed="succeeded")
    found = {row[0] for row in many_rows(db, [subject])}
    assert found == set(again.chunk_ids)
    assert not found & set(first.chunk_ids)


def test_only_the_configured_models_succeeded_embeddings_are_in_scope(db: Database) -> None:
    with db.transaction() as conn:
        subject = new_subject(conn)
        wanted = add_version(conn, subject, texts=("wanted",))
        other = add_version(conn, subject, texts=("another model",), model="other@1")
        add_version(conn, subject, texts=("a failed embed run",), embed="failed")
        add_version(conn, subject, texts=("not embedded",), embed=None)
    assert {row[0] for row in many_rows(db, [subject])} == set(wanted.chunk_ids)
    assert {row[0] for row in many_rows(db, [subject], model="other@1")} == set(other.chunk_ids)


def test_the_coverage_of_a_list_of_one_equals_the_one_subject_coverage_and_several_are_the_sum(
    db: Database, three: list[UUID]
) -> None:
    singles, whole = coverages(db, three)
    assert singles[0].not_embedded == 1  # the waiting document
    for subject, single in zip(three, singles, strict=True):
        _, alone = coverages(db, [subject])
        assert alone == single
    assert whole == Coverage(
        embedded=sum(c.embedded for c in singles),
        not_embedded=sum(c.not_embedded for c in singles),
    )


def test_the_coverage_and_the_scan_are_one_population(db: Database) -> None:
    """What the coverage counts as embedded is what the scan returns, and what it counts in all is
    the chunks of the latest succeeded chunk runs: not every chunk there is (which the report of the
    evaluation counts, and why a run with a second chunk run of a version is refused)."""
    with db.transaction() as conn:
        subject = new_subject(conn)
        first = add_version(conn, subject, texts=("a", "b"))
        add_rechunk(conn, first, texts=("c", "d", "e"), embed="succeeded")
        add_version(conn, subject, texts=("f",), embed=None)
        every = conn.execute("SELECT count(*) AS n FROM text_chunk").fetchone()
        latest = conn.execute(
            """
            SELECT count(*) AS n FROM text_chunk AS c
            WHERE c.processing_run_id IN (
                SELECT DISTINCT ON (r.document_version_id) r.id
                FROM processing_run AS r
                JOIN document_version AS v ON v.id = r.document_version_id
                JOIN document AS d ON d.id = v.document_id
                WHERE r.stage = 'chunk' AND r.status = 'succeeded' AND d.subject_id = %s
                ORDER BY r.document_version_id, r.finished_at DESC, r.id DESC
            )
            """,
            (subject,),
        ).fetchone()
    assert every is not None
    assert latest is not None
    _, whole = coverages(db, [subject])
    scanned = many_rows(db, [subject])
    assert whole.embedded == len(scanned) == 3
    assert whole.embedded + whole.not_embedded == latest["n"] == 4
    assert every["n"] == 6  # the two chunks of the first run are still stored, and out of scope
