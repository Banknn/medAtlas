"""The worker claims a queued run, executes it, and records what happened (ADR-0004, ADR-0013)."""

import logging
import threading
from datetime import timedelta
from uuid import UUID

import pytest

from medatlas.document.client.blob_store import BlobStore
from medatlas.platform.db import Connection, Database
from medatlas.platform.logging import JsonFormatter
from medatlas.processing.repo import run_repo
from medatlas.processing.service import run_service, worker_service
from medatlas.processing.type.run import (
    ProcessingRun,
    RunErrorCode,
    StageError,
    StageHandler,
)
from tests.db.processing_helpers import (
    parse_handlers,
    queue_parse,
    runs_of,
    segment_paths,
    upload,
)

SENTINEL = "SENTINEL-DIAGNOSIS-TEXT"


def _statuses(db: Database, version_id: UUID) -> list[tuple[int, str, str | None]]:
    return [(r.attempt, r.status, r.error_code) for r in runs_of(db, version_id)]


def _logged(caplog: pytest.LogCaptureFixture) -> str:
    formatter = JsonFormatter()
    return "\n".join(formatter.format(record) for record in caplog.records)


def _always_fails(code: RunErrorCode, *, retryable: bool) -> StageHandler:
    def handler(conn: Connection, run: ProcessingRun) -> None:
        raise StageError(code, retryable=retryable)

    return handler


# --- claiming and executing ---------------------------------------------------------------------


def test_with_nothing_queued_there_is_nothing_to_do(db: Database, store: BlobStore) -> None:
    assert worker_service.run_next(db, parse_handlers(store)) is False


def test_the_oldest_queued_run_is_executed_first(db: Database, store: BlobStore) -> None:
    runs = [queue_parse(db, upload(db, store, f"doc {n}".encode())) for n in range(3)]
    seen: list[UUID] = []

    def record(conn: Connection, run: ProcessingRun) -> None:
        seen.append(run.id)

    while worker_service.run_next(db, {"parse": record}):
        pass
    assert seen == [run.id for run in runs]


def test_a_run_is_running_while_its_handler_works_and_succeeded_afterwards(
    db: Database, store: BlobStore
) -> None:
    run = queue_parse(db, upload(db, store))
    during: list[ProcessingRun] = []

    def look(conn: Connection, claimed: ProcessingRun) -> None:
        during.append(run_service.get_run(db, claimed.id))  # what the rest of the system sees

    assert worker_service.run_next(db, {"parse": look}) is True
    assert [r.status for r in during] == ["running"]
    assert during[0].started_at is not None

    done = run_service.get_run(db, run.id)
    assert done.status == "succeeded"
    assert done.started_at is not None
    assert done.finished_at is not None
    assert done.finished_at >= done.started_at
    assert done.error_code is None


def test_a_successful_parse_commits_its_segments_with_its_success(
    db: Database, store: BlobStore
) -> None:
    run = queue_parse(db, upload(db, store, b"One.\n\nTwo.\n\nThree."))
    assert worker_service.run_next(db, parse_handlers(store)) is True
    assert run_service.get_run(db, run.id).status == "succeeded"
    assert segment_paths(db, run.id) == ["p1", "p2", "p3"]


def test_a_handler_that_fails_leaves_none_of_its_work_behind(
    db: Database, store: BlobStore
) -> None:
    document = upload(db, store)
    run = queue_parse(db, document)

    def write_then_fail(conn: Connection, claimed: ProcessingRun) -> None:
        conn.execute(
            "INSERT INTO segment (document_version_id, parse_run_id, kind, ordinal, path, text) "
            "VALUES (%s, %s, 'paragraph', 1, 'p1', 'half-written')",
            (claimed.document_version_id, claimed.id),
        )
        raise StageError("limit_exceeded", retryable=False)

    worker_service.run_next(db, {"parse": write_then_fail})
    assert run_service.get_run(db, run.id).status == "failed"
    assert segment_paths(db, run.id) == []


# --- failures and retries -----------------------------------------------------------------------


def test_a_failure_that_cannot_be_fixed_by_trying_again_is_final(
    db: Database, store: BlobStore
) -> None:
    document = upload(db, store)
    queue_parse(db, document)
    worker_service.run_next(db, {"parse": _always_fails("limit_exceeded", retryable=False)})
    assert _statuses(db, document.latest_version.id) == [(1, "failed", "limit_exceeded")]
    assert worker_service.run_next(db, parse_handlers(store)) is False


def test_a_retryable_failure_queues_the_next_attempt_linked_to_it(
    db: Database, store: BlobStore
) -> None:
    document = upload(db, store)
    first = queue_parse(db, document)
    worker_service.run_next(db, {"parse": _always_fails("internal_error", retryable=True)})

    runs = runs_of(db, document.latest_version.id)
    assert [(r.attempt, r.status) for r in runs] == [(1, "failed"), (2, "queued")]
    assert runs[1].retry_of_run_id == first.id
    assert (runs[1].component_name, runs[1].component_version) == (
        first.component_name,
        first.component_version,
    )


def test_retries_are_bounded_and_the_last_failure_is_final(db: Database, store: BlobStore) -> None:
    document = upload(db, store)
    queue_parse(db, document)
    failing = {"parse": _always_fails("internal_error", retryable=True)}

    executed = 0
    # Capped well above the bound, so a worker that never stops retrying fails this test rather
    # than hanging it.
    while executed < 10 and worker_service.run_next(db, failing, max_attempts=3):
        executed += 1

    assert executed == 3
    runs = runs_of(db, document.latest_version.id)
    assert [(r.attempt, r.status, r.error_code) for r in runs] == [
        (1, "failed", "internal_error"),
        (2, "failed", "internal_error"),
        (3, "failed", "internal_error"),
    ]
    assert [r.retry_of_run_id for r in runs] == [None, runs[0].id, runs[1].id]


def test_a_retry_that_succeeds_ends_the_chain(db: Database, store: BlobStore) -> None:
    document = upload(db, store)
    queue_parse(db, document)
    worker_service.run_next(db, {"parse": _always_fails("internal_error", retryable=True)})
    assert worker_service.run_next(db, parse_handlers(store)) is True
    assert _statuses(db, document.latest_version.id) == [
        (1, "failed", "internal_error"),
        (2, "succeeded", None),
    ]
    assert worker_service.run_next(db, parse_handlers(store)) is False


def test_an_unexpected_error_is_recorded_as_a_code_and_never_as_its_message(
    db: Database, store: BlobStore, caplog: pytest.LogCaptureFixture
) -> None:
    document = upload(db, store, f"SYNTHETIC. {SENTINEL}".encode())
    queue_parse(db, document)

    def explode(conn: Connection, run: ProcessingRun) -> None:
        raise RuntimeError(f"cannot read {SENTINEL}")

    caplog.set_level(logging.DEBUG)
    worker_service.run_next(db, {"parse": explode})

    runs = runs_of(db, document.latest_version.id)
    assert [(r.status, r.error_code) for r in runs] == [
        ("failed", "internal_error"),
        ("queued", None),
    ]
    assert SENTINEL not in repr(runs)
    output = _logged(caplog)
    assert "stage raised an unexpected error" in output  # it was logged ...
    assert SENTINEL not in output  # ... without the message that carried document text


def test_a_run_for_a_stage_nobody_handles_fails_for_good(db: Database, store: BlobStore) -> None:
    document = upload(db, store)
    queue_parse(db, document)
    worker_service.run_next(db, {})
    assert _statuses(db, document.latest_version.id) == [(1, "failed", "component_unavailable")]


# --- a worker that dies -------------------------------------------------------------------------


def _claim_and_abandon(db: Database) -> None:
    """Claim the next run and never finish it: what a worker that was killed leaves behind."""
    with db.transaction() as conn:
        assert run_repo.claim_next(conn) is not None


def test_a_run_whose_worker_died_is_failed_and_retried(db: Database, store: BlobStore) -> None:
    document = upload(db, store)
    queue_parse(db, document)
    _claim_and_abandon(db)

    assert worker_service.recover_abandoned(db, abandoned_after=timedelta(0)) == 1
    runs = runs_of(db, document.latest_version.id)
    assert [(r.attempt, r.status, r.error_code) for r in runs] == [
        (1, "failed", "worker_lost"),
        (2, "queued", None),
    ]
    assert worker_service.run_next(db, parse_handlers(store)) is True  # the retry then succeeds


def test_a_run_that_has_only_just_started_is_left_alone(db: Database, store: BlobStore) -> None:
    document = upload(db, store)
    queue_parse(db, document)
    _claim_and_abandon(db)
    assert worker_service.recover_abandoned(db) == 0  # the default lease is minutes long
    assert _statuses(db, document.latest_version.id) == [(1, "running", None)]


def test_a_worker_that_was_given_up_on_cannot_commit_its_work(
    db: Database, store: BlobStore, caplog: pytest.LogCaptureFixture
) -> None:
    """A slow worker whose run was declared abandoned must not also leave its output behind."""
    document = upload(db, store)
    queue_parse(db, document)

    def slow_worker(conn: Connection, run: ProcessingRun) -> None:
        # While it is still working, another worker decides it is dead and takes the run over ...
        worker_service.recover_abandoned(db, abandoned_after=timedelta(0))
        # ... and then this one writes its output and carries on to finish.
        conn.execute(
            "INSERT INTO segment (document_version_id, parse_run_id, kind, ordinal, path, text) "
            "VALUES (%s, %s, 'paragraph', 1, 'p1', 'late output')",
            (run.document_version_id, run.id),
        )

    caplog.set_level(logging.DEBUG)
    worker_service.run_next(db, {"parse": slow_worker}, abandoned_after=timedelta(hours=1))

    runs = runs_of(db, document.latest_version.id)
    assert [(r.attempt, r.status, r.error_code) for r in runs] == [
        (1, "failed", "worker_lost"),
        (2, "queued", None),
    ]
    assert segment_paths(db, runs[0].id) == []
    assert "finished by another worker" in _logged(caplog)


# --- the loop -----------------------------------------------------------------------------------


def test_the_worker_loop_runs_what_is_queued_and_stops_when_told(
    db: Database, store: BlobStore
) -> None:
    documents = [upload(db, store, f"doc {n}".encode()) for n in range(3)]
    for document in documents:
        queue_parse(db, document)
    stop = threading.Event()
    done: list[UUID] = []

    def handler(conn: Connection, run: ProcessingRun) -> None:
        done.append(run.id)
        if len(done) == 3:
            stop.set()

    worker_service.run_forever(db, {"parse": handler}, stop, poll_interval=0.01)
    assert len(done) == 3


def test_an_idle_worker_waits_and_then_picks_up_new_work(db: Database, store: BlobStore) -> None:
    stop = threading.Event()
    handled = threading.Event()

    def handler(conn: Connection, run: ProcessingRun) -> None:
        handled.set()

    worker = threading.Thread(
        target=worker_service.run_forever,
        args=(db, {"parse": handler}, stop),
        kwargs={"poll_interval": 0.01},
    )
    worker.start()
    try:
        queue_parse(db, upload(db, store))  # queued while the worker is already idling
        assert handled.wait(timeout=10)
    finally:
        stop.set()
        worker.join(timeout=10)
    assert not worker.is_alive()


def test_the_worker_loop_survives_an_iteration_that_fails(
    db: Database, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    stop = threading.Event()
    calls: list[int] = []

    def fails_once(*args: object, **kwargs: object) -> bool:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError(SENTINEL)
        stop.set()
        return False

    monkeypatch.setattr(worker_service, "run_next", fails_once)
    caplog.set_level(logging.DEBUG)
    worker_service.run_forever(db, {}, stop, poll_interval=0.01)

    assert len(calls) == 2  # it went round again after the failure
    output = _logged(caplog)
    assert "worker iteration failed" in output
    assert SENTINEL not in output
