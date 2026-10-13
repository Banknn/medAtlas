"""Two-phase stages through the worker (ADR-0013 amendment, ADR-0014).

A stage that calls a model prepares with no transaction open and commits in the transaction in which
its run becomes `succeeded`. These tests run stages through the real worker and watch the database
from a separate connection, so they prove the rule where it matters rather than in a helper.
"""

import logging
from datetime import timedelta

import psycopg
import pytest

from medatlas.ai.client.fake_provider import FakeProvider
from medatlas.ai.service import structured_output
from medatlas.ai.type.provider import (
    Completion,
    GenerationRequest,
    ProviderCapabilities,
    ProviderResult,
)
from medatlas.document.client.blob_store import BlobStore
from medatlas.platform.db import Connection, Database, assert_no_transaction_open
from medatlas.platform.logging import JsonFormatter
from medatlas.processing.repo import run_repo
from medatlas.processing.service import run_service, worker_service
from medatlas.processing.type.run import (
    ProcessingRun,
    RunAbandonedError,
    Stage,
    StageContext,
    StageError,
    StageOutcome,
)
from tests.ai_support import ECHO, GOOD_JSON, MODEL, key
from tests.db.processing_helpers import queue_extract

SEGMENT_SQL = (
    "INSERT INTO segment (document_version_id, parse_run_id, kind, ordinal, path, text) "
    "VALUES (%s, %s, 'paragraph', 99, 'p99', 'written by a commit phase')"
)


def _segments_written(db: Database, parse_run_id: object) -> int:
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT count(*) AS n FROM segment WHERE parse_run_id = %s AND ordinal = 99",
            (parse_run_id,),
        ).fetchone()
    assert row is not None
    n: int = row["n"]
    return n


def _stage(prepare: object = None, commit: object = None) -> Stage[object]:
    """A stage whose phases default to doing nothing."""
    return Stage(
        prepare=prepare or (lambda run, context: "prepared"),  # type: ignore[arg-type]
        commit=commit or (lambda conn, run, prepared: None),  # type: ignore[arg-type]
    )


# --- the phases ---------------------------------------------------------------------------------


def test_prepare_runs_with_no_transaction_open_and_hands_its_result_to_commit(
    db: Database, store: BlobStore
) -> None:
    run = queue_extract(db, store)
    seen: dict[str, object] = {}

    def prepare(claimed: ProcessingRun, context: StageContext) -> str:
        assert_no_transaction_open("a prepare phase")
        seen["status_in_prepare"] = run_service.get_run(db, claimed.id).status
        return "the prepared result"

    def commit(conn: Connection, claimed: ProcessingRun, prepared: str) -> None:
        seen["prepared"] = prepared
        with pytest.raises(Exception, match="must not run"):
            assert_no_transaction_open("a model call")  # the commit phase is in a transaction

    assert worker_service.run_next(db, {"extract": _stage(prepare, commit)}) is True
    assert seen == {"status_in_prepare": "running", "prepared": "the prepared result"}
    assert run_service.get_run(db, run.id).status == "succeeded"


def test_the_commit_phase_writes_its_output_and_the_success_together(
    db: Database, store: BlobStore
) -> None:
    run = queue_extract(db, store)

    def commit(conn: Connection, claimed: ProcessingRun, prepared: object) -> StageOutcome:
        conn.execute(SEGMENT_SQL, (claimed.document_version_id, claimed.parent_run_id))
        return StageOutcome(proposals_accepted=3, proposals_corroborated=1, proposals_rejected=2)

    assert worker_service.run_next(db, {"extract": _stage(commit=commit)}) is True
    done = run_service.get_run(db, run.id)
    assert done.status == "succeeded"
    assert (done.proposals_accepted, done.proposals_corroborated, done.proposals_rejected) == (
        3,
        1,
        2,
    )
    assert _segments_written(db, run.parent_run_id) == 1


def test_a_commit_that_fails_leaves_none_of_its_output_and_no_summary(
    db: Database, store: BlobStore
) -> None:
    run = queue_extract(db, store)

    def commit(conn: Connection, claimed: ProcessingRun, prepared: object) -> StageOutcome:
        conn.execute(SEGMENT_SQL, (claimed.document_version_id, claimed.parent_run_id))
        raise StageError("model_output_invalid", retryable=False)

    worker_service.run_next(db, {"extract": _stage(commit=commit)})
    failed = run_service.get_run(db, run.id)
    assert (failed.status, failed.error_code) == ("failed", "model_output_invalid")
    assert failed.proposals_accepted is None
    assert _segments_written(db, run.parent_run_id) == 0


def test_a_prepare_that_fails_never_reaches_commit_and_writes_nothing(
    db: Database, store: BlobStore
) -> None:
    run = queue_extract(db, store)
    committed: list[str] = []

    def prepare(claimed: ProcessingRun, context: StageContext) -> str:
        raise StageError("no_recorded_response", retryable=False)

    def commit(conn: Connection, claimed: ProcessingRun, prepared: str) -> None:
        committed.append("commit ran")

    worker_service.run_next(db, {"extract": _stage(prepare, commit)})
    assert committed == []
    failed = run_service.get_run(db, run.id)
    assert (failed.status, failed.error_code) == ("failed", "no_recorded_response")


def test_an_unexpected_error_in_prepare_is_retried_with_the_runs_attributes_carried_over(
    db: Database, store: BlobStore
) -> None:
    run = queue_extract(db, store)

    def prepare(claimed: ProcessingRun, context: StageContext) -> str:
        raise RuntimeError("SENTINEL-IN-A-PREPARE-ERROR")

    worker_service.run_next(db, {"extract": _stage(prepare)})
    runs = run_service.list_runs(
        db, limit=10, cursor=None, document_version_id=run.document_version_id, stage="extract"
    ).items
    first, retry = sorted(runs, key=lambda r: r.attempt)
    assert (first.status, first.error_code) == ("failed", "internal_error")
    assert (retry.status, retry.attempt, retry.retry_of_run_id) == ("queued", 2, first.id)
    # What the run was queued for is carried over, so the retry does the same work.
    assert (retry.parent_run_id, retry.prompt_version_id, retry.provider, retry.model) == (
        first.parent_run_id,
        first.prompt_version_id,
        first.provider,
        first.model,
    )


def test_a_stage_the_worker_has_no_code_for_fails_without_retry(
    db: Database, store: BlobStore
) -> None:
    run = queue_extract(db, store)
    worker_service.run_next(db, {})  # no handler for 'extract'
    failed = run_service.get_run(db, run.id)
    assert (failed.status, failed.error_code) == ("failed", "component_unavailable")


# --- the model is never called inside a transaction ---------------------------------------------


def test_a_model_called_from_a_stage_the_worker_runs_has_no_transaction_open(
    db: Database, store: BlobStore, writable_database_url: str
) -> None:
    """ADR-0014's rule, checked from outside: no session is idle in a transaction in the call."""
    run = queue_extract(db, store)
    idle_in_transaction: list[int] = []

    class Watching:
        name = "watching"
        capabilities = ProviderCapabilities(structured_output=True, embeddings=False)

        def generate_structured(self, request: GenerationRequest) -> ProviderResult:
            with psycopg.connect(writable_database_url, autocommit=True) as watcher:
                row = watcher.execute(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE datname = current_database() AND state LIKE 'idle in transaction%'"
                ).fetchone()
            assert row is not None
            idle_in_transaction.append(row[0])
            return Completion(text=GOOD_JSON, model=MODEL)

    def prepare(claimed: ProcessingRun, context: StageContext) -> str:
        context.heartbeat()
        result = structured_output.generate(
            context.db, Watching(), ECHO, {"topic": "pears"}, max_attempts=1
        )
        return result.outcome

    assert worker_service.run_next(db, {"extract": _stage(prepare)}) is True
    assert idle_in_transaction == [0]
    assert run_service.get_run(db, run.id).status == "succeeded"


def test_a_model_call_in_a_single_phase_stage_is_refused_and_fails_the_run_safely(
    db: Database, store: BlobStore, caplog: pytest.LogCaptureFixture
) -> None:
    """A stage that forgot to be two-phase cannot call a model: the helper refuses, at run time."""
    run = queue_extract(db, store)
    provider = FakeProvider({key("pears"): [Completion(text=GOOD_JSON, model=MODEL)]})

    def single_phase(conn: Connection, claimed: ProcessingRun) -> None:
        structured_output.generate(db, provider, ECHO, {"topic": "pears"})

    caplog.set_level(logging.INFO)
    worker_service.run_next(db, {"extract": single_phase})
    assert provider.requests == []  # nothing was sent
    failed = run_service.get_run(db, run.id)
    assert (failed.status, failed.error_code) == ("failed", "internal_error")
    logged = "\n".join(JsonFormatter().format(record) for record in caplog.records)
    assert "TransactionOpenError" in logged


def test_the_calls_a_stage_made_survive_a_failure_in_its_commit(
    db: Database, store: BlobStore
) -> None:
    queue_extract(db, store)
    provider = FakeProvider({key("pears"): [Completion(text=GOOD_JSON, model=MODEL)]})

    def prepare(claimed: ProcessingRun, context: StageContext) -> str:
        structured_output.generate(context.db, provider, ECHO, {"topic": "pears"})
        return "prepared"

    def commit(conn: Connection, claimed: ProcessingRun, prepared: str) -> None:
        raise StageError("model_output_invalid", retryable=False)

    worker_service.run_next(db, {"extract": _stage(prepare, commit)})
    with db.transaction() as conn:
        row = conn.execute("SELECT count(*) AS n FROM ai_invocation").fetchone()
    assert row == {"n": 1}  # the record of what the model said is not rolled back with the output


# --- the heartbeat and the lease ----------------------------------------------------------------


def test_a_heartbeat_is_recorded_while_the_run_is_running(db: Database, store: BlobStore) -> None:
    run = queue_extract(db, store)
    beats: list[object] = []

    def prepare(claimed: ProcessingRun, context: StageContext) -> str:
        context.heartbeat()
        with db.transaction() as conn:
            row = conn.execute(
                "SELECT started_at, heartbeat_at FROM processing_run WHERE id = %s", (claimed.id,)
            ).fetchone()
        assert row is not None
        beats.append(row["heartbeat_at"] >= row["started_at"])
        return "prepared"

    worker_service.run_next(db, {"extract": _stage(prepare)})
    assert beats == [True]
    assert run_service.get_run(db, run.id).status == "succeeded"


def test_a_run_that_keeps_sending_heartbeats_is_not_taken_for_abandoned(
    db: Database, store: BlobStore
) -> None:
    run = queue_extract(db, store)
    with db.transaction() as conn:
        claimed = run_repo.claim_next(conn)
        assert claimed is not None
        # The run started long ago but has been heard from just now.
        conn.execute(
            "UPDATE processing_run SET heartbeat_at = clock_timestamp() WHERE id = %s", (run.id,)
        )
    assert worker_service.recover_abandoned(db, abandoned_after=timedelta(seconds=30)) == 0
    assert run_service.get_run(db, run.id).status == "running"


def test_a_run_that_has_gone_silent_is_failed_and_retried(db: Database, store: BlobStore) -> None:
    run = queue_extract(db, store)
    with db.transaction() as conn:
        run_repo.claim_next(conn)
    assert worker_service.recover_abandoned(db, abandoned_after=timedelta(0)) == 1
    failed = run_service.get_run(db, run.id)
    assert (failed.status, failed.error_code) == ("failed", "worker_lost")


def test_the_lease_counts_from_the_last_heartbeat_not_from_the_start(
    db: Database, store: BlobStore
) -> None:
    """Silence is what is measured: an old start with a fresh heartbeat is alive."""
    run = queue_extract(db, store)
    with db.transaction() as conn:
        run_repo.claim_next(conn)
        conn.execute(
            "UPDATE processing_run SET heartbeat_at = clock_timestamp() + interval '1 hour' "
            "WHERE id = %s",
            (run.id,),
        )
    assert worker_service.recover_abandoned(db, abandoned_after=timedelta(0)) == 0


def test_a_stage_given_up_on_learns_it_at_its_next_heartbeat_and_writes_nothing(
    db: Database, store: BlobStore
) -> None:
    run = queue_extract(db, store)
    committed: list[str] = []

    def prepare(claimed: ProcessingRun, context: StageContext) -> str:
        # While this stage is silent, another worker judges it abandoned.
        worker_service.recover_abandoned(db, abandoned_after=timedelta(0))
        context.heartbeat()  # raises: the run is no longer this worker's
        return "unreachable"

    def commit(conn: Connection, claimed: ProcessingRun, prepared: str) -> None:
        committed.append("commit ran")

    assert worker_service.run_next(db, {"extract": _stage(prepare, commit)}) is True
    assert committed == []
    assert run_service.get_run(db, run.id).error_code == "worker_lost"


def test_a_stage_given_up_on_that_commits_anyway_has_its_output_rolled_back(
    db: Database, store: BlobStore
) -> None:
    """The guarantee ADR-0013 gave a single-phase handler holds for a two-phase stage too."""
    run = queue_extract(db, store)

    def prepare(claimed: ProcessingRun, context: StageContext) -> str:
        worker_service.recover_abandoned(db, abandoned_after=timedelta(0))
        return "finished its slow work after being given up on"

    def commit(conn: Connection, claimed: ProcessingRun, prepared: str) -> None:
        conn.execute(SEGMENT_SQL, (claimed.document_version_id, claimed.parent_run_id))

    worker_service.run_next(db, {"extract": _stage(prepare, commit)})
    assert _segments_written(db, run.parent_run_id) == 0
    assert run_service.get_run(db, run.id).error_code == "worker_lost"


def test_the_heartbeat_of_a_run_taken_over_raises_the_abandoned_error(
    db: Database, store: BlobStore
) -> None:
    run = queue_extract(db, store)
    raised: list[bool] = []

    def prepare(claimed: ProcessingRun, context: StageContext) -> str:
        worker_service.recover_abandoned(db, abandoned_after=timedelta(0))
        try:
            context.heartbeat()
        except RunAbandonedError:
            raised.append(True)
            raise
        return "unreachable"

    worker_service.run_next(db, {"extract": _stage(prepare)})
    assert raised == [True]
    assert run_service.get_run(db, run.id).status == "failed"


# --- single-phase handlers are unchanged --------------------------------------------------------


def test_a_single_phase_handler_still_works_exactly_as_before(
    db: Database, store: BlobStore
) -> None:
    run = queue_extract(db, store)
    seen: list[str] = []

    def handler(conn: Connection, claimed: ProcessingRun) -> None:
        seen.append(claimed.stage)

    assert worker_service.run_next(db, {"extract": handler}) is True
    assert seen == ["extract"]
    done = run_service.get_run(db, run.id)
    assert (done.status, done.proposals_accepted) == ("succeeded", None)
