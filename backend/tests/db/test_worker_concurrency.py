"""Several workers at once must execute every queued run exactly once (ADR-0004, ADR-0013)."""

import threading
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID

import pytest

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import parse_service
from medatlas.platform.db import Connection, Database
from medatlas.processing.repo import run_repo
from medatlas.processing.service import run_service, worker_service
from medatlas.processing.type.run import ProcessingRun
from tests.db.processing_helpers import queue_parse, upload

WORKERS = 4


def _together[T](work: Callable[[int], T]) -> list[T]:
    """Run `work` on several threads released at the same moment, to provoke a race."""
    barrier = threading.Barrier(WORKERS)

    def start(index: int) -> T:
        barrier.wait()
        return work(index)

    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(start, range(WORKERS)))


def test_one_queued_run_goes_to_exactly_one_of_several_workers_claiming_at_once(
    db: Database, store: BlobStore
) -> None:
    queue_parse(db, upload(db, store))

    def claim(_: int) -> UUID | None:
        with db.transaction() as conn:
            run = run_repo.claim_next(conn)
            time.sleep(0.05)  # keep the claim open so the others really do collide with it
            return run.id if run else None

    claimed = [run_id for run_id in _together(claim) if run_id is not None]
    assert len(claimed) == 1


def test_a_worker_is_not_held_up_by_a_run_another_worker_is_still_claiming(
    db: Database, store: BlobStore
) -> None:
    """With two runs queued, a second worker gets the second at once: not nothing, not a wait."""
    first = queue_parse(db, upload(db, store, b"first"))
    second = queue_parse(db, upload(db, store, b"second"))

    with db.transaction() as claiming:
        claimed_first = run_repo.claim_next(claiming)  # left open: the claim is not committed yet
        with db.transaction() as other:
            other.execute(
                "SET LOCAL lock_timeout = '2s'"
            )  # a wait would fail the test, not hang it
            claimed_second = run_repo.claim_next(other)

    assert claimed_first is not None
    assert claimed_second is not None
    assert (claimed_first.id, claimed_second.id) == (first.id, second.id)


def test_many_runs_drained_by_many_workers_are_each_executed_once(
    db: Database, store: BlobStore
) -> None:
    runs = [queue_parse(db, upload(db, store, f"document {n}".encode())) for n in range(24)]
    executed: Counter[UUID] = Counter()
    guard = threading.Lock()

    def count(conn: Connection, run: ProcessingRun) -> None:
        time.sleep(0.002)  # a little work, so the workers overlap
        with guard:
            executed[run.id] += 1

    def drain(_: int) -> int:
        done = 0
        while worker_service.run_next(db, {"parse": count}):
            done += 1
        return done

    per_worker = _together(drain)

    assert sum(per_worker) == len(runs)
    assert executed == Counter({run.id: 1 for run in runs})
    assert {run_service.get_run(db, run.id).status for run in runs} == {"succeeded"}


def test_the_same_parse_requested_at_once_is_queued_once(
    db: Database, store: BlobStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    document = upload(db, store)
    real_find_live = run_repo.find_live

    def slow_find_live(*args: Any, **kwargs: Any) -> Any:
        found = real_find_live(*args, **kwargs)
        time.sleep(0.05)  # widen the gap between "is there a run?" and "queue one", to force a race
        return found

    monkeypatch.setattr(run_repo, "find_live", slow_find_live)

    results = _together(
        lambda _: parse_service.start_parse(db, document.id, document.latest_version.id)
    )

    assert sum(result.created for result in results) == 1
    assert len({result.run.id for result in results}) == 1


@pytest.mark.parametrize("workers", [2, 4])
def test_workers_that_drain_real_parses_leave_every_version_with_one_complete_parse(
    db: Database, store: BlobStore, workers: int
) -> None:
    documents = [upload(db, store, f"One {n}.\n\nTwo {n}.".encode()) for n in range(12)]
    for document in documents:
        queue_parse(db, document)

    def drain(_: int) -> None:
        while worker_service.run_next(db, {"parse": parse_service.stage_handler(store)}):
            pass

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(drain, range(workers)))

    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT r.document_version_id, r.status, count(s.id) AS segments "
            "FROM processing_run r LEFT JOIN segment s ON s.parse_run_id = r.id "
            "GROUP BY r.id, r.document_version_id, r.status"
        ).fetchall()
    assert len(rows) == len(documents)
    assert {(row["status"], row["segments"]) for row in rows} == {("succeeded", 2)}
