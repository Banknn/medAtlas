"""SQL for the processing_run table. Persistence only: no decisions about what the results mean.

Times that record when something happened use `clock_timestamp()`, the real time, not `now()`, which
is the start of the transaction. A run is claimed in a transaction that may have begun before the
run was committed, and `started_at` must never be earlier than `queued_at`.
"""

from collections.abc import Sequence
from datetime import timedelta
from typing import Any
from uuid import UUID

from medatlas.platform.db import Connection
from medatlas.platform.pagination import PageCursor
from medatlas.processing.type.run import ProcessingRun, StageOutcome

_COLUMNS = (
    "id, stage, document_version_id, status, attempt, retry_of_run_id, component_name, "
    "component_version, queued_at, started_at, finished_at, error_code, parent_run_id, "
    "prompt_version_id, provider, model, proposals_accepted, proposals_corroborated, "
    "proposals_rejected"
)


def _to_run(row: dict[str, Any]) -> ProcessingRun:
    return ProcessingRun(
        id=row["id"],
        stage=row["stage"],
        document_version_id=row["document_version_id"],
        status=row["status"],
        attempt=row["attempt"],
        retry_of_run_id=row["retry_of_run_id"],
        component_name=row["component_name"],
        component_version=row["component_version"],
        queued_at=row["queued_at"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        error_code=row["error_code"],
        parent_run_id=row["parent_run_id"],
        prompt_version_id=row["prompt_version_id"],
        provider=row["provider"],
        model=row["model"],
        proposals_accepted=row["proposals_accepted"],
        proposals_corroborated=row["proposals_corroborated"],
        proposals_rejected=row["proposals_rejected"],
    )


def insert_queued(
    conn: Connection,
    *,
    stage: str,
    document_version_id: UUID,
    component_name: str,
    component_version: str,
    attempt: int = 1,
    retry_of_run_id: UUID | None = None,
    parent_run_id: UUID | None = None,
    prompt_version_id: UUID | None = None,
    provider: str | None = None,
    model: str | None = None,
) -> ProcessingRun:
    row = conn.execute(
        f"""
        INSERT INTO processing_run
            (stage, document_version_id, status, attempt, retry_of_run_id, component_name,
             component_version, parent_run_id, prompt_version_id, provider, model)
        VALUES (%s, %s, 'queued', %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING {_COLUMNS}
        """,  # noqa: S608  (constant column list, no user input)
        (
            stage,
            document_version_id,
            attempt,
            retry_of_run_id,
            component_name,
            component_version,
            parent_run_id,
            prompt_version_id,
            provider,
            model,
        ),
    ).fetchone()
    assert row is not None  # noqa: S101  (the statement always yields a row)
    return _to_run(row)


def get(conn: Connection, run_id: UUID) -> ProcessingRun | None:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM processing_run WHERE id = %s",  # noqa: S608  (constant column list, no user input)
        (run_id,),
    ).fetchone()
    return _to_run(row) if row else None


def find_live(
    conn: Connection,
    *,
    stage: str,
    document_version_id: UUID,
    component_name: str,
    component_version: str,
    parent_run_id: UUID | None = None,
    provider: str | None = None,
    model: str | None = None,
) -> ProcessingRun | None:
    """The queued, running, or succeeded run for this work, if there is one (at most one exists).

    Work is identified by the stage, the version, the component, and, for a run that has them, the
    run whose output it uses and the provider and model. `IS NOT DISTINCT FROM` makes "none" equal
    to "none", as the database's unique index does.
    """
    row = conn.execute(
        f"""
        SELECT {_COLUMNS} FROM processing_run
        WHERE stage = %s AND document_version_id = %s AND component_name = %s
          AND component_version = %s AND status IN ('queued', 'running', 'succeeded')
          AND parent_run_id IS NOT DISTINCT FROM %s
          AND provider IS NOT DISTINCT FROM %s AND model IS NOT DISTINCT FROM %s
        """,  # noqa: S608  (constant column list, no user input)
        (
            stage,
            document_version_id,
            component_name,
            component_version,
            parent_run_id,
            provider,
            model,
        ),
    ).fetchone()
    return _to_run(row) if row else None


def find_live_for_parent_and_model(
    conn: Connection,
    *,
    stage: str,
    document_version_id: UUID,
    parent_run_id: UUID,
    model: str,
) -> ProcessingRun | None:
    """The queued, running, or succeeded run of this stage for this version, parent run, and model,
    whatever its component and component version (ADR-0025 P-21b). The oldest, if there are several.

    `find_live` is stricter: it also matches the component and its version, as the database's
    unique index does.
    """
    row = conn.execute(
        f"""
        SELECT {_COLUMNS} FROM processing_run
        WHERE stage = %s AND document_version_id = %s AND parent_run_id = %s AND model = %s
          AND status IN ('queued', 'running', 'succeeded')
        ORDER BY queued_at, id
        LIMIT 1
        """,  # noqa: S608  (constant column list, no user input)
        (stage, document_version_id, parent_run_id, model),
    ).fetchone()
    return _to_run(row) if row else None


def latest_succeeded(
    conn: Connection, *, stage: str, document_version_id: UUID
) -> ProcessingRun | None:
    row = conn.execute(
        f"""
        SELECT {_COLUMNS} FROM processing_run
        WHERE stage = %s AND document_version_id = %s AND status = 'succeeded'
        ORDER BY finished_at DESC, id DESC
        LIMIT 1
        """,  # noqa: S608  (constant column list, no user input)
        (stage, document_version_id),
    ).fetchone()
    return _to_run(row) if row else None


def any_succeeded(conn: Connection, *, stage: str, document_version_ids: Sequence[UUID]) -> bool:
    """Whether a run of `stage` has succeeded for any of these versions."""
    row = conn.execute(
        """
        SELECT EXISTS (
            SELECT 1 FROM processing_run
            WHERE stage = %s AND status = 'succeeded' AND document_version_id = ANY(%s)
        ) AS found
        """,
        (stage, list(document_version_ids)),
    ).fetchone()
    assert row is not None  # noqa: S101  (EXISTS always yields a row)
    return bool(row["found"])


def list_page(
    conn: Connection,
    *,
    limit: int,
    after: PageCursor | None,
    document_version_id: UUID | None,
    stage: str | None,
) -> list[ProcessingRun]:
    """Newest first, optionally filtered. Fetches `limit + 1` rows to detect a next page."""
    conditions: list[str] = []
    params: list[Any] = []
    if document_version_id is not None:
        conditions.append("document_version_id = %s")
        params.append(document_version_id)
    if stage is not None:
        conditions.append("stage = %s")
        params.append(stage)
    if after is not None:
        conditions.append("(queued_at, id) < (%s, %s)")
        params.extend([after.created_at, after.id])
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    params.append(limit + 1)
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM processing_run{where} ORDER BY queued_at DESC, id DESC LIMIT %s",  # noqa: S608  (constant text, values are bound parameters)
        params,
    ).fetchall()
    return [_to_run(row) for row in rows]


def claim_next(conn: Connection) -> ProcessingRun | None:
    """Mark the oldest queued run as running and return it, or None if nothing is queued.

    `FOR UPDATE SKIP LOCKED` makes concurrent workers pass over a run another worker is claiming,
    so each queued run is handed to exactly one of them (ADR-0013).
    """
    row = conn.execute(
        f"""
        UPDATE processing_run
        SET status = 'running', started_at = clock_timestamp()
        WHERE id = (
            SELECT id FROM processing_run
            WHERE status = 'queued'
            ORDER BY queued_at, id
            LIMIT 1
            FOR UPDATE SKIP LOCKED
        )
        RETURNING {_COLUMNS}
        """  # noqa: S608  (constant column list, no user input)
    ).fetchone()
    return _to_run(row) if row else None


def mark_succeeded(conn: Connection, run_id: UUID, outcome: StageOutcome | None = None) -> bool:
    """Finish a running run. False if it was not running any more (another worker took it over).

    A stage that checks model proposals reports its counts here, so they are committed with the
    success.
    """
    result = conn.execute(
        """
        UPDATE processing_run
        SET status = 'succeeded', finished_at = clock_timestamp(),
            proposals_accepted = %s, proposals_corroborated = %s, proposals_rejected = %s
        WHERE id = %s AND status = 'running'
        """,
        (
            outcome.proposals_accepted if outcome else None,
            outcome.proposals_corroborated if outcome else None,
            outcome.proposals_rejected if outcome else None,
            run_id,
        ),
    )
    return result.rowcount == 1


def record_heartbeat(conn: Connection, run_id: UUID) -> bool:
    """Say a running run is alive. False if it is not running any more (taken over by a worker)."""
    result = conn.execute(
        "UPDATE processing_run SET heartbeat_at = clock_timestamp() "
        "WHERE id = %s AND status = 'running'",
        (run_id,),
    )
    return result.rowcount == 1


def mark_failed(conn: Connection, run_id: UUID, error_code: str) -> bool:
    """Fail a running run with a code from the closed set. False if it was not running any more."""
    result = conn.execute(
        """
        UPDATE processing_run
        SET status = 'failed', finished_at = clock_timestamp(), error_code = %s
        WHERE id = %s AND status = 'running'
        """,
        (error_code, run_id),
    )
    return result.rowcount == 1


def list_abandoned(conn: Connection, *, older_than: timedelta) -> list[ProcessingRun]:
    """Running runs silent for more than `older_than`, locked so that one worker takes each.

    Silent means no heartbeat (or, for a run that never sent one, no start) in that long.
    """
    rows = conn.execute(
        f"""
        SELECT {_COLUMNS} FROM processing_run
        WHERE status = 'running'
          AND coalesce(heartbeat_at, started_at) < clock_timestamp() - %s
        ORDER BY started_at, id
        FOR UPDATE SKIP LOCKED
        """,  # noqa: S608  (constant column list, no user input)
        (older_than,),
    ).fetchall()
    return [_to_run(row) for row in rows]
