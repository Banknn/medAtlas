"""Types for the processing module: runs, their states, and what a stage handler may signal.

This module knows nothing about documents or medicine. A run names the thing it works on by id and
the component that works on it by name and version.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from medatlas.platform.db import Connection

RunStage = Literal["parse"]
RunStatus = Literal["queued", "running", "succeeded", "failed"]
# The whole stored error. A closed set, so no document text can end up in a run record.
RunErrorCode = Literal[
    "source_unavailable", "limit_exceeded", "component_unavailable", "worker_lost", "internal_error"
]


@dataclass(frozen=True)
class ProcessingRun:
    """One attempt at one stage. A queued run is the job; the row is also the audit record."""

    id: UUID
    stage: RunStage
    document_version_id: UUID
    status: RunStatus
    attempt: int
    retry_of_run_id: UUID | None
    component_name: str
    component_version: str
    queued_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_code: RunErrorCode | None


@dataclass(frozen=True)
class EnqueuedRun:
    """Result of asking for a run: `created` is False if an equivalent live run already existed."""

    run: ProcessingRun
    created: bool


class StageError(Exception):
    """Raised by a stage handler for a failure it understands.

    `code` is the whole error that is stored and shown, so the message is just the code: nothing
    about the input can travel with it. `retryable` says whether trying again could help.
    """

    def __init__(self, code: RunErrorCode, *, retryable: bool) -> None:
        super().__init__(code)
        self.code: RunErrorCode = code
        self.retryable = retryable


# A stage handler does the work of one run inside the transaction the worker opened, and returns
# normally on success. The worker records the outcome in that same transaction, so a handler's
# writes and its run's `succeeded` status are committed together or not at all.
StageHandler = Callable[[Connection, ProcessingRun], None]


class ProcessingRunResponse(BaseModel):
    id: UUID
    stage: RunStage
    document_version_id: UUID
    status: RunStatus
    attempt: int
    retry_of_run_id: UUID | None
    component_name: str
    component_version: str
    queued_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_code: RunErrorCode | None

    @classmethod
    def from_run(cls, run: ProcessingRun) -> "ProcessingRunResponse":
        return cls(
            id=run.id,
            stage=run.stage,
            document_version_id=run.document_version_id,
            status=run.status,
            attempt=run.attempt,
            retry_of_run_id=run.retry_of_run_id,
            component_name=run.component_name,
            component_version=run.component_version,
            queued_at=run.queued_at,
            started_at=run.started_at,
            finished_at=run.finished_at,
            error_code=run.error_code,
        )


class ProcessingRunPageResponse(BaseModel):
    items: list[ProcessingRunResponse]
    next_cursor: str | None
