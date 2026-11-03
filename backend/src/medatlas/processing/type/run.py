"""Types for the processing module: runs, their states, and what a stage handler may signal.

This module knows nothing about documents or medicine. A run names the thing it works on by id and
the component that works on it by name and version; a run that uses a model also names the prompt
version, provider, and model it was queued for (DATA-MODEL 3.14, 3.15).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from medatlas.platform.db import Connection, Database

RunStage = Literal["parse", "extract", "normalize", "chunk", "embed"]
RunStatus = Literal["queued", "running", "succeeded", "failed"]
# The whole stored error. A closed set, so no document text can end up in a run record.
RunErrorCode = Literal[
    "source_unavailable",
    "limit_exceeded",
    "component_unavailable",
    "worker_lost",
    "internal_error",
    "provider_unavailable",
    "no_recorded_response",
    "model_refused",
    "model_output_invalid",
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
    # What a run that works on another run's output, and with a model, was queued for. All None for
    # a parse. `parent_run_id` is the run whose output is its input: a parse for an extraction or a
    # chunking, a chunk run for an embedding (which names a provider and a model, and no prompt).
    parent_run_id: UUID | None = None
    prompt_version_id: UUID | None = None
    provider: str | None = None
    model: str | None = None
    # The run-level validation summary of a stage that checks model proposals: how many passed every
    # check, how many of those matched a fact that already existed, and how many were rejected.
    proposals_accepted: int | None = None
    proposals_corroborated: int | None = None
    proposals_rejected: int | None = None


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


# A single-phase stage handler does the work of one run inside the transaction the worker opened,
# and returns normally on success. The worker records the outcome in that same transaction, so a
# handler's writes and its run's `succeeded` status are committed together or not at all. It is for
# stages that are short and call no model: a model call inside a transaction is refused at run time
# (ADR-0014).
StageHandler = Callable[[Connection, ProcessingRun], None]


class RunAbandonedError(Exception):
    """The run is no longer this worker's: it was judged abandoned and finished by another."""


@dataclass(frozen=True)
class StageOutcome:
    """What a two-phase stage reports about its proposals; the worker stores it with `succeeded`."""

    proposals_accepted: int
    proposals_corroborated: int
    proposals_rejected: int


@dataclass(frozen=True)
class StageContext:
    """What the prepare phase of a stage is given.

    `db` is for short transactions of its own (reading its input, recording a model call), never
    held open across a model call. `heartbeat` says the stage is alive; a stage calls it before
    each slow step. It raises `RunAbandonedError` if the run is no longer this worker's, so a stage
    stops working for a run that was given up on.
    """

    db: Database
    heartbeat: Callable[[], None]


@dataclass(frozen=True)
class Stage[P]:
    """A two-phase stage, for work that calls a model (ADR-0013 amendment).

    `prepare` runs with **no transaction open**. It may call a model, as slowly as it needs, and
    keeps its result in memory. `commit` then runs inside the worker's transaction, writes the
    output, and returns what to record; the worker marks the run `succeeded` in that same
    transaction, so the output and the success are committed together or not at all, exactly as
    for a single-phase handler. A failure in `prepare` writes no output.
    """

    prepare: Callable[[ProcessingRun, StageContext], P]
    commit: Callable[[Connection, ProcessingRun, P], StageOutcome | None]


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
    parent_run_id: UUID | None
    provider: str | None
    model: str | None
    proposals_accepted: int | None
    proposals_corroborated: int | None
    proposals_rejected: int | None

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
            parent_run_id=run.parent_run_id,
            provider=run.provider,
            model=run.model,
            proposals_accepted=run.proposals_accepted,
            proposals_corroborated=run.proposals_corroborated,
            proposals_rejected=run.proposals_rejected,
        )


class ProcessingRunPageResponse(BaseModel):
    items: list[ProcessingRunResponse]
    next_cursor: str | None
