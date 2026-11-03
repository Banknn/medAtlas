"""Asking for processing runs and reading them.

Functions that take a `Database` open their own transaction. Functions that take a `Connection` are
called inside a transaction opened by another module's service, so that a run is queued in the same
transaction as whatever made it necessary (docs/ARCHITECTURE.md section 3.3).
"""

from collections.abc import Sequence
from uuid import UUID

from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from medatlas.platform.pagination import Page, PageCursor, build_page, decode_cursor
from medatlas.processing.repo import run_repo
from medatlas.processing.type.run import EnqueuedRun, ProcessingRun


def enqueue(
    conn: Connection,
    *,
    stage: str,
    document_version_id: UUID,
    component_name: str,
    component_version: str,
    parent_run_id: UUID | None = None,
    prompt_version_id: UUID | None = None,
    provider: str | None = None,
    model: str | None = None,
) -> EnqueuedRun:
    """Queue a run, unless the same work is already queued, running, or done.

    Work is "the same" when stage, version, and component (name and version) match, and, for a run
    that has them, the run whose output it uses and the provider and model. A failed run does not
    count, so asking again after a failure queues a new one. The database allows only one live run
    per work item; callers serialise their requests (the owning module locks the document row) so
    that two requests cannot both decide to insert.
    """
    existing = run_repo.find_live(
        conn,
        stage=stage,
        document_version_id=document_version_id,
        component_name=component_name,
        component_version=component_version,
        parent_run_id=parent_run_id,
        provider=provider,
        model=model,
    )
    if existing is not None:
        return EnqueuedRun(run=existing, created=False)
    queued = run_repo.insert_queued(
        conn,
        stage=stage,
        document_version_id=document_version_id,
        component_name=component_name,
        component_version=component_version,
        parent_run_id=parent_run_id,
        prompt_version_id=prompt_version_id,
        provider=provider,
        model=model,
    )
    return EnqueuedRun(run=queued, created=True)


def enqueue_once_per_parent_and_model(
    conn: Connection,
    *,
    stage: str,
    document_version_id: UUID,
    component_name: str,
    component_version: str,
    parent_run_id: UUID,
    provider: str,
    model: str,
) -> EnqueuedRun:
    """Queue a run, unless one is queued, running, or done for the same version, parent run, and
    model, whatever its component or its version (ADR-0025 P-21b).

    This is the exception to `enqueue`, whose idea of "the same work" includes the component's
    version. For a stage whose output is unique per input and model (an embedding is), a new
    version of the code is not new work: only a new parent run or a new model is. The caller
    serialises requests, as for `enqueue`.
    """
    existing = run_repo.find_live_for_parent_and_model(
        conn,
        stage=stage,
        document_version_id=document_version_id,
        parent_run_id=parent_run_id,
        model=model,
    )
    if existing is not None:
        return EnqueuedRun(run=existing, created=False)
    queued = run_repo.insert_queued(
        conn,
        stage=stage,
        document_version_id=document_version_id,
        component_name=component_name,
        component_version=component_version,
        parent_run_id=parent_run_id,
        provider=provider,
        model=model,
    )
    return EnqueuedRun(run=queued, created=True)


def latest_succeeded(
    conn: Connection, *, stage: str, document_version_id: UUID
) -> ProcessingRun | None:
    """The run whose output is "current" for a version: the most recently finished success."""
    return run_repo.latest_succeeded(conn, stage=stage, document_version_id=document_version_id)


def any_succeeded(conn: Connection, *, stage: str, document_version_ids: Sequence[UUID]) -> bool:
    """Whether a run of `stage` has succeeded for any of these versions.

    A module that must not depend on the module a stage belongs to (a document cannot depend on
    search) asks here whether the stage has done its work for a document's versions.
    """
    return run_repo.any_succeeded(conn, stage=stage, document_version_ids=document_version_ids)


def find_run_in_transaction(conn: Connection, run_id: UUID) -> ProcessingRun | None:
    return run_repo.get(conn, run_id)


def get_run_in_transaction(conn: Connection, run_id: UUID) -> ProcessingRun:
    run = run_repo.get(conn, run_id)
    if run is None:
        raise AppError("processing_run_not_found", "Processing run not found", status_code=404)
    return run


def get_run(db: Database, run_id: UUID) -> ProcessingRun:
    with db.transaction() as conn:
        return get_run_in_transaction(conn, run_id)


def list_runs(
    db: Database,
    *,
    limit: int,
    cursor: str | None,
    document_version_id: UUID | None,
    stage: str | None,
) -> Page[ProcessingRun]:
    after = decode_cursor(cursor) if cursor else None
    with db.transaction() as conn:
        rows = run_repo.list_page(
            conn, limit=limit, after=after, document_version_id=document_version_id, stage=stage
        )
    return build_page(rows, limit, lambda r: PageCursor(created_at=r.queued_at, id=r.id))
