"""The database itself must refuse processing runs that break the rules (ADR-0004, ADR-0013).

Each test inserts valid rows with the helpers and then breaks exactly one rule.
"""

from uuid import UUID, uuid4

import pytest
from psycopg import errors

from medatlas.platform.db import Connection
from tests.db.helpers import new_document, new_run, new_version

ERROR_CODES = (
    "source_unavailable",
    "limit_exceeded",
    "component_unavailable",
    "worker_lost",
    "internal_error",
)


def _version(conn: Connection, content: bytes = b"Synthetic text.") -> UUID:
    return new_version(conn, new_document(conn), content=content)


# --- what a run is ------------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["queued", "running", "succeeded", "failed"])
def test_a_run_in_each_status_can_be_recorded(conn: Connection, status: str) -> None:
    assert new_run(conn, _version(conn), status=status)


def test_only_the_parse_stage_exists_so_far(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_run(conn, _version(conn), stage="extract")


def test_a_status_must_be_a_known_one(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_run(conn, _version(conn), status="cancelled", started_at=None, finished_at=None)


def test_a_run_must_refer_to_a_real_document_version(conn: Connection) -> None:
    with pytest.raises(errors.ForeignKeyViolation):
        new_run(conn, uuid4())


def test_an_attempt_number_starts_at_one(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_run(conn, _version(conn), attempt=0)


@pytest.mark.parametrize("name", ["", "Plain Text", "9text", "has-dash", "x" * 51])
def test_a_component_name_must_be_a_plain_identifier(conn: Connection, name: str) -> None:
    with pytest.raises(errors.CheckViolation):
        new_run(conn, _version(conn), component_name=name)


@pytest.mark.parametrize("version", ["", "1 2", "x" * 33])
def test_a_component_version_must_be_short_and_plain(conn: Connection, version: str) -> None:
    with pytest.raises(errors.CheckViolation):
        new_run(conn, _version(conn), component_version=version)


# --- timestamps and the error agree with the status ---------------------------------------------


def test_a_queued_run_has_not_started(conn: Connection) -> None:
    with pytest.raises(errors.CheckViolation):
        new_run(conn, _version(conn), status="queued", started_at="2026-10-01T09:01:00Z")


def test_a_running_run_has_started_and_not_finished(conn: Connection) -> None:
    version = _version(conn)
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, status="running", started_at=None)
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, status="running", finished_at="2026-10-01T09:05:00Z")


@pytest.mark.parametrize("status", ["succeeded", "failed"])
def test_a_finished_run_has_started_and_finished(conn: Connection, status: str) -> None:
    version = _version(conn)
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, status=status, finished_at=None)
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, status=status, started_at=None)


def test_a_run_cannot_start_before_it_was_queued_or_finish_before_it_started(
    conn: Connection,
) -> None:
    version = _version(conn)
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, status="running", started_at="2026-10-01T08:00:00Z")
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, status="succeeded", finished_at="2026-10-01T09:00:30Z")


def test_a_failed_run_says_why_and_a_run_that_did_not_fail_does_not(conn: Connection) -> None:
    version = _version(conn)
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, status="failed", error_code=None)
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, status="succeeded", error_code="internal_error")
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, status="queued", error_code="internal_error")


@pytest.mark.parametrize("code", ERROR_CODES)
def test_every_error_code_in_the_closed_set_is_accepted(conn: Connection, code: str) -> None:
    assert new_run(conn, _version(conn), status="failed", error_code=code)


def test_an_error_code_outside_the_closed_set_is_refused(conn: Connection) -> None:
    """The error is a code, not text, so no document content can be stored in it."""
    with pytest.raises(errors.CheckViolation):
        new_run(conn, _version(conn), status="failed", error_code="SENTINEL-DIAGNOSIS-TEXT")


# --- retries ------------------------------------------------------------------------------------


def test_the_first_attempt_has_no_predecessor_and_a_later_one_has(conn: Connection) -> None:
    version = _version(conn)
    first = new_run(conn, version, status="failed")
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, attempt=1, retry_of_run_id=first)
    with pytest.raises(errors.CheckViolation):
        new_run(conn, version, attempt=2)
    assert new_run(conn, version, attempt=2, retry_of_run_id=first)


def test_a_retry_must_follow_a_run_of_the_same_version(conn: Connection) -> None:
    other = new_run(conn, _version(conn, b"another version"), status="failed")
    with pytest.raises(errors.ForeignKeyViolation):
        new_run(conn, _version(conn), attempt=2, retry_of_run_id=other)


def test_a_retry_must_follow_a_run_that_exists(conn: Connection) -> None:
    with pytest.raises(errors.ForeignKeyViolation):
        new_run(conn, _version(conn), attempt=2, retry_of_run_id=uuid4())


# --- one live run per component -----------------------------------------------------------------


@pytest.mark.parametrize("live", ["queued", "running", "succeeded"])
def test_the_same_parse_is_never_queued_or_stored_twice(conn: Connection, live: str) -> None:
    version = _version(conn)
    new_run(conn, version, status=live)
    with pytest.raises(errors.UniqueViolation):
        new_run(conn, version, status="queued")


def test_failed_runs_are_history_and_do_not_block_a_new_one(conn: Connection) -> None:
    version = _version(conn)
    new_run(conn, version, status="failed")
    new_run(conn, version, status="failed")
    assert new_run(conn, version, status="queued")


def test_a_newer_component_version_or_another_document_version_is_a_different_parse(
    conn: Connection,
) -> None:
    version = _version(conn)
    new_run(conn, version, status="succeeded")
    assert new_run(conn, version, component_version="2")
    assert new_run(conn, version, component_name="markdown")
    assert new_run(conn, _version(conn, b"another version"))


# --- a run only moves forward, and is never deleted ---------------------------------------------


def _start(conn: Connection, run_id: UUID) -> None:
    conn.execute(
        "UPDATE processing_run SET status = 'running', started_at = clock_timestamp() "
        "WHERE id = %s",
        (run_id,),
    )


def _finish(conn: Connection, run_id: UUID, status: str, error_code: str | None = None) -> None:
    conn.execute(
        "UPDATE processing_run SET status = %s, finished_at = clock_timestamp(), error_code = %s "
        "WHERE id = %s",
        (status, error_code, run_id),
    )


def test_a_run_moves_from_queued_to_running_to_succeeded(conn: Connection) -> None:
    run = new_run(conn, _version(conn), queued_at="2026-10-01T09:00:00Z")
    _start(conn, run)
    _finish(conn, run, "succeeded")
    row = conn.execute("SELECT status FROM processing_run WHERE id = %s", (run,)).fetchone()
    assert row == {"status": "succeeded"}


def test_a_running_run_can_fail_with_a_reason(conn: Connection) -> None:
    run = new_run(conn, _version(conn), queued_at="2026-10-01T09:00:00Z")
    _start(conn, run)
    _finish(conn, run, "failed", "worker_lost")


@pytest.mark.parametrize(
    ("from_status", "to_status"),
    [("queued", "succeeded"), ("queued", "failed"), ("running", "queued")],
)
def test_a_run_cannot_skip_or_go_back(conn: Connection, from_status: str, to_status: str) -> None:
    run = new_run(conn, _version(conn), status=from_status)
    with pytest.raises(errors.IntegrityConstraintViolation, match="cannot move"):
        conn.execute(
            "UPDATE processing_run SET status = %s, started_at = NULL, finished_at = NULL, "
            "error_code = NULL WHERE id = %s",
            (to_status, run),
        )


@pytest.mark.parametrize("status", ["succeeded", "failed"])
def test_a_finished_run_can_never_be_changed(conn: Connection, status: str) -> None:
    run = new_run(conn, _version(conn), status=status)
    with pytest.raises(errors.IntegrityConstraintViolation, match="immutable"):
        conn.execute(
            "UPDATE processing_run SET finished_at = clock_timestamp() WHERE id = %s", (run,)
        )


@pytest.mark.parametrize(
    "assignment", ["attempt = 2", "component_version = '2'", "component_name = 'markdown'"]
)
def test_what_a_run_is_cannot_be_changed_while_it_is_queued(
    conn: Connection, assignment: str
) -> None:
    run = new_run(conn, _version(conn))
    with pytest.raises(errors.IntegrityConstraintViolation, match="identity"):
        conn.execute(f"UPDATE processing_run SET {assignment} WHERE id = %s", (run,))  # noqa: S608  (constant text, no user input)


def test_the_version_a_run_belongs_to_cannot_be_changed(conn: Connection) -> None:
    run = new_run(conn, _version(conn))
    with pytest.raises(errors.IntegrityConstraintViolation, match="identity"):
        conn.execute(
            "UPDATE processing_run SET document_version_id = %s WHERE id = %s",
            (_version(conn, b"another version"), run),
        )


@pytest.mark.parametrize("status", ["queued", "running", "succeeded", "failed"])
def test_a_run_is_never_deleted(conn: Connection, status: str) -> None:
    run = new_run(conn, _version(conn), status=status)
    with pytest.raises(errors.IntegrityConstraintViolation, match="never deleted"):
        conn.execute("DELETE FROM processing_run WHERE id = %s", (run,))
