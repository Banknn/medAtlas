"""The worker: claim a queued run, execute it with the handler for its stage, record what happened.

The worker is generic. It does not know what any stage does: the entry point hands it one handler
per stage (ADR-0013), so `processing` never imports the modules whose work it runs.

One run at a time goes through these steps:

1. claim: the run becomes `running` (committed straight away, so other workers and the UI see it);
2. prepare (two-phase stages only): the stage does its slow work, including calls to a model, with
   **no transaction open**, calling `heartbeat` before each slow step so that the lease measures
   silence rather than total time (ADR-0013 amendment, ADR-0014);
3. commit: the stage writes its output and the run becomes `succeeded` in the *same* transaction, so
   the output and the success are committed together or not at all. A single-phase handler (short,
   no model call) does all its work here;
4. on failure only, record it: the run becomes `failed` with an error code, and, when trying again
   could help and attempts remain, a new queued attempt is linked to it.

Logs carry identifiers, counts, and durations, never input or exception messages
(docs/ARCHITECTURE.md section 10).
"""

import logging
import threading
import time
from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from medatlas.platform.db import Connection, Database
from medatlas.processing.repo import run_repo
from medatlas.processing.type.run import (
    ProcessingRun,
    RunAbandonedError,
    RunErrorCode,
    Stage,
    StageContext,
    StageError,
    StageHandler,
)

logger = logging.getLogger("medatlas.worker")

# What the entry point gives the worker for a stage: a two-phase `Stage`, or a single-phase handler.
StageSpec = Stage[Any] | StageHandler

# Three attempts in all: the first, and two retries.
MAX_ATTEMPTS = 3
# A run that has been silent this long (no heartbeat since, or no start for a run that never sent
# one) is assumed to belong to a worker that died. A stage that makes slow calls sends a heartbeat
# before each, so this only has to be longer than the longest single step, not the whole stage.
ABANDONED_AFTER = timedelta(minutes=10)
POLL_INTERVAL_SECONDS = 2.0


class _NoLongerRunningError(Exception):
    """The run was finished by someone else (judged abandoned) while this worker still held it."""


def _as_stage(spec: StageSpec) -> Stage[Any]:
    """A single-phase handler is a stage with nothing to prepare, whose commit is the handler."""
    if isinstance(spec, Stage):
        return spec
    handler = spec
    return Stage(
        prepare=lambda run, context: None,
        commit=lambda conn, run, _prepared: handler(conn, run) or None,
    )


def _context_for(db: Database, run: ProcessingRun) -> StageContext:
    def heartbeat() -> None:
        with db.transaction() as conn:
            alive = run_repo.record_heartbeat(conn, run.id)
        if not alive:
            raise RunAbandonedError

    return StageContext(db=db, heartbeat=heartbeat)


def _fields(run: ProcessingRun, **extra: Any) -> dict[str, dict[str, Any]]:
    return {"fields": {"run_id": str(run.id), "stage": run.stage, "attempt": run.attempt, **extra}}


def _record_failure(
    conn: Connection,
    run: ProcessingRun,
    code: RunErrorCode,
    *,
    retryable: bool,
    max_attempts: int,
) -> tuple[bool, ProcessingRun | None]:
    """Fail a running run and, if worthwhile, queue its next attempt. Returns (recorded, retry).

    `recorded` is False when the run was no longer running, so someone else already dealt with it.
    """
    if not run_repo.mark_failed(conn, run.id, code):
        return False, None
    if not retryable or run.attempt >= max_attempts:
        return True, None
    retry = run_repo.insert_queued(
        conn,
        stage=run.stage,
        document_version_id=run.document_version_id,
        component_name=run.component_name,
        component_version=run.component_version,
        attempt=run.attempt + 1,
        retry_of_run_id=run.id,
        parent_run_id=run.parent_run_id,
        prompt_version_id=run.prompt_version_id,
        provider=run.provider,
        model=run.model,
    )
    return True, retry


def recover_abandoned(
    db: Database,
    *,
    abandoned_after: timedelta = ABANDONED_AFTER,
    max_attempts: int = MAX_ATTEMPTS,
) -> int:
    """Fail runs whose worker seems to have died, so they are retried instead of stuck forever."""
    with db.transaction() as conn:
        stuck = run_repo.list_abandoned(conn, older_than=abandoned_after)
        outcomes = [
            _record_failure(conn, run, "worker_lost", retryable=True, max_attempts=max_attempts)
            for run in stuck
        ]
    for run, (_, retry) in zip(stuck, outcomes, strict=True):
        logger.warning(
            "run abandoned by its worker",
            extra=_fields(run, error_code="worker_lost", will_retry=retry is not None),
        )
    return len(stuck)


def run_next(
    db: Database,
    handlers: Mapping[str, StageSpec],
    *,
    max_attempts: int = MAX_ATTEMPTS,
    abandoned_after: timedelta = ABANDONED_AFTER,
) -> bool:
    """Execute the oldest queued run, if any. Returns whether there was one."""
    recover_abandoned(db, abandoned_after=abandoned_after, max_attempts=max_attempts)
    with db.transaction() as conn:
        run = run_repo.claim_next(conn)
    if run is None:
        return False

    started = time.perf_counter()
    logger.info("run started", extra=_fields(run))
    code: RunErrorCode
    retryable: bool
    try:
        spec = handlers.get(run.stage)
        if spec is None:
            raise StageError("component_unavailable", retryable=False)
        stage = _as_stage(spec)
        prepared = stage.prepare(run, _context_for(db, run))  # no transaction is open here
        with db.transaction() as conn:
            outcome = stage.commit(conn, run, prepared)
            if not run_repo.mark_succeeded(conn, run.id, outcome):
                raise _NoLongerRunningError
    except (_NoLongerRunningError, RunAbandonedError):
        # Its output was rolled back with the transaction (or never written), so nothing from this
        # attempt remains.
        logger.warning("run was finished by another worker; discarded", extra=_fields(run))
        return True
    except StageError as error:
        code, retryable = error.code, error.retryable
    except Exception:
        # Class and stack frames only, never the message: it could carry document text.
        logger.error("stage raised an unexpected error", extra=_fields(run), exc_info=True)
        code, retryable = "internal_error", True
    else:
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        logger.info("run succeeded", extra=_fields(run, duration_ms=duration_ms))
        return True

    with db.transaction() as conn:
        recorded, retry = _record_failure(
            conn, run, code, retryable=retryable, max_attempts=max_attempts
        )
    logger.warning(
        "run failed" if recorded else "run was finished by another worker; discarded",
        extra=_fields(
            run,
            error_code=code,
            will_retry=retry is not None,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
        ),
    )
    return True


def run_forever(
    db: Database,
    handlers: Mapping[str, StageSpec],
    stop: threading.Event,
    *,
    poll_interval: float = POLL_INTERVAL_SECONDS,
) -> None:
    """Execute queued runs until `stop` is set, waiting `poll_interval` when none is queued."""
    logger.info("worker started", extra={"fields": {"stages": sorted(handlers)}})
    while not stop.is_set():
        try:
            worked = run_next(db, handlers)
        except Exception:
            # The database may be briefly unavailable; keep the worker alive and try again.
            logger.error("worker iteration failed", exc_info=True)
            worked = False
        if not worked:
            stop.wait(poll_interval)
    logger.info("worker stopped")
