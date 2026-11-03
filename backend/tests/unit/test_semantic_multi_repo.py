"""The SQL of the scan across subjects is the one-subject SQL, its subject test applied to a list.

Whether it returns the same rows is for a database (the union tests of the database suite). What can
be checked without one is how the SQL is made: that its scope and filters are the closed module's
own, rewritten and not copied (so the two cannot drift), that no subject is left as a single id,
that nothing orders the rows that carry vectors (D6), what is bound, and that no subject is an
error and not an empty answer. The "connection" records the SQL it is given and returns nothing.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import uuid4

import pytest

from medatlas.platform.db import Connection
from medatlas.search.repo import semantic_multi_repo, semantic_search_repo

SUBJECTS = [uuid4(), uuid4()]
MANY = "= ANY(%(subjects)s::uuid[])"
ONE = "= %(subject)s"


class _Cursor:
    def __init__(self, calls: list[tuple[str, Any]], name: str | None) -> None:
        self.calls = calls
        self.name = name

    def execute(self, sql: str, params: Any) -> None:
        self.calls.append((sql, params))

    def fetchmany(self, _size: int) -> list[Any]:
        return []

    def fetchone(self) -> dict[str, int]:
        return {"embedded": 2, "not_embedded": 1}


class _Recorder:
    """A connection that records the SQL it is given."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.cursor_names: list[str | None] = []

    @contextmanager
    def cursor(self, name: str | None = None) -> Iterator[_Cursor]:
        self.cursor_names.append(name)
        yield _Cursor(self.calls, name)

    def execute(self, sql: str, params: Any) -> _Cursor:
        cursor = _Cursor(self.calls, None)
        cursor.execute(sql, params)
        return cursor

    @property
    def connection(self) -> Connection:
        return self  # type: ignore[return-value]


def test_the_fragments_are_the_closed_modules_own_with_the_subject_test_rewritten() -> None:
    for mine, theirs in (
        (semantic_multi_repo._CURRENT_RUNS, semantic_search_repo._CURRENT_RUNS),
        (semantic_multi_repo._FILTERS, semantic_search_repo._FILTERS),
    ):
        assert mine.count(MANY) == 1
        assert "%(subject)s" not in mine
        assert mine.replace(MANY, ONE) == theirs  # nothing else differs: scope and filters are one


def test_a_fragment_that_no_longer_has_one_subject_test_stops_the_module_loading() -> None:
    with pytest.raises(RuntimeError, match="no longer tests the subject"):
        semantic_multi_repo._for_subjects("WHERE a = 1")
    with pytest.raises(RuntimeError, match="no longer tests the subject"):
        semantic_multi_repo._for_subjects(f"WHERE a {ONE} AND b {ONE}")
    with pytest.raises(RuntimeError, match="somewhere this does not rewrite"):
        semantic_multi_repo._for_subjects(f"WHERE a {ONE} AND b <> %(subject)s")


def test_the_scan_binds_the_list_and_the_scope_and_orders_nothing() -> None:
    conn = _Recorder()
    batches = list(
        semantic_multi_repo.scan_subjects(
            conn.connection,
            subject_ids=SUBJECTS,
            model="m@1",
            document_types=["note"],
            date_from=None,
            date_to=None,
        )
    )
    assert batches == []
    ((sql, params),) = conn.calls
    assert MANY in sql
    assert "%(subject)s" not in sql
    assert "ORDER BY" not in sql.replace("ORDER BY r.document_version_id", "")  # D6: Python orders
    assert "e.vector" in sql
    assert params == {
        "subjects": SUBJECTS,
        "model": "m@1",
        "types": ["note"],
        "date_from": None,
        "date_to": None,
    }
    assert conn.cursor_names == ["semantic_scan_subjects"]  # a named server-side cursor


def test_the_coverage_counts_all_the_subjects_the_same_way_as_the_one_subject_query() -> None:
    conn = _Recorder()
    coverage = semantic_multi_repo.coverage_subjects(
        conn.connection,
        subject_ids=SUBJECTS,
        model="m@1",
        document_types=None,
        date_from=None,
        date_to=None,
    )
    assert (coverage.embedded, coverage.not_embedded) == (2, 1)
    ((sql, params),) = conn.calls
    assert MANY in sql
    assert "%(subject)s" not in sql
    assert "LEFT JOIN embedding" in sql  # the passages not embedded are counted, not dropped
    assert params["subjects"] == SUBJECTS


def test_no_subject_is_an_error_and_never_an_empty_scope() -> None:
    conn = _Recorder()
    with pytest.raises(ValueError, match="at least one subject"):
        next(
            semantic_multi_repo.scan_subjects(
                conn.connection,
                subject_ids=[],
                model="m@1",
                document_types=None,
                date_from=None,
                date_to=None,
            )
        )
    with pytest.raises(ValueError, match="at least one subject"):
        semantic_multi_repo.coverage_subjects(
            conn.connection,
            subject_ids=[],
            model="m@1",
            document_types=None,
            date_from=None,
            date_to=None,
        )
    assert conn.calls == []  # nothing was sent


def _normal(sql: str) -> str:
    """The statement with every run of white space made one space: a layout is not a statement."""
    return " ".join(sql.split())


def _scan_statements() -> tuple[tuple[str, Any], tuple[str, Any]]:
    """The one statement of the one-subject scan and the one of the scan across subjects."""
    one, many = _Recorder(), _Recorder()
    list(
        semantic_search_repo.scan(
            one.connection,
            subject_id=SUBJECTS[0],
            model="m@1",
            document_types=["note"],
            date_from=None,
            date_to=None,
        )
    )
    list(
        semantic_multi_repo.scan_subjects(
            many.connection,
            subject_ids=SUBJECTS,
            model="m@1",
            document_types=["note"],
            date_from=None,
            date_to=None,
        )
    )
    assert one.cursor_names == ["semantic_scan"]
    assert many.cursor_names == ["semantic_scan_subjects"]
    return one.calls[0], many.calls[0]


def _coverage_statements() -> tuple[tuple[str, Any], tuple[str, Any]]:
    one, many = _Recorder(), _Recorder()
    semantic_search_repo.coverage(
        one.connection,
        subject_id=SUBJECTS[0],
        model="m@1",
        document_types=["note"],
        date_from=None,
        date_to=None,
    )
    semantic_multi_repo.coverage_subjects(
        many.connection,
        subject_ids=SUBJECTS,
        model="m@1",
        document_types=["note"],
        date_from=None,
        date_to=None,
    )
    return one.calls[0], many.calls[0]


def test_the_whole_scan_statement_is_the_one_subject_one_with_a_list() -> None:
    """Not only the fragments: the SELECT list, the joins, and the filters are compared too, so a
    change to one scan that is not made to the other fails here and not in a comparison."""
    (one_sql, one_params), (many_sql, many_params) = _scan_statements()
    assert _normal(many_sql.replace(MANY, ONE)) == _normal(one_sql)
    assert one_params.pop("subject") == SUBJECTS[0]
    assert many_params.pop("subjects") == SUBJECTS
    assert many_params == one_params  # the model, the types, and the dates are bound the same way


def test_the_whole_coverage_statement_is_the_one_subject_one_with_a_list() -> None:
    (one_sql, one_params), (many_sql, many_params) = _coverage_statements()
    assert _normal(many_sql.replace(MANY, ONE)) == _normal(one_sql)
    assert one_params.pop("subject") == SUBJECTS[0]
    assert many_params.pop("subjects") == SUBJECTS
    assert many_params == one_params


def test_the_scan_and_the_coverage_read_one_population_of_passages() -> None:
    """What the coverage counts as embedded is what the scan can return: the same scope, the same
    filters, and the same embedding rows (the model, and an embed run that succeeded)."""
    (_, _), (scan_sql, _) = _scan_statements()
    (_, _), (coverage_sql, _) = _coverage_statements()
    scan, coverage = _normal(scan_sql), _normal(coverage_sql)
    for shared in (
        _normal(semantic_multi_repo._CURRENT_RUNS),
        _normal(semantic_multi_repo._FILTERS),
        "JOIN embedding AS e ON e.text_chunk_id = c.id AND e.model = %(model)s",
        "JOIN processing_run AS er ON er.id = e.processing_run_id AND er.status = 'succeeded'",
    ):
        assert shared in scan, shared
        assert shared in coverage, shared
    assert " JOIN embedding AS e" in scan  # the scan returns only what is embedded
    assert "LEFT JOIN embedding AS e" in coverage  # the coverage also counts what is not
