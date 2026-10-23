"""Chunking a document version: asking for it, and doing it when the worker runs it.

Asking is an API action and only queues a `processing_run` (nothing is chunked in the request).
The worker later calls the handler built here, which reads the segments of the parse the run was
queued for, splits their text (`chunker.py`), and writes the chunks, all inside the transaction in
which the worker marks the run succeeded. The stage calls no model. It needs a subject, because
chunks enter subject-scoped retrieval (ADR-0005), and a parse, because chunks are pieces of its
segments.
"""

import logging
from uuid import UUID

from medatlas.document.service import version_source_service
from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from medatlas.processing.service import run_service
from medatlas.processing.type.run import EnqueuedRun, ProcessingRun, StageError, StageHandler
from medatlas.search.repo import chunk_repo
from medatlas.search.service import chunker
from medatlas.search.type.chunking import CHUNK_COMPONENT, CHUNK_VERSION, ChunkRow

STAGE = "chunk"
logger = logging.getLogger(__name__)


def start_chunk(db: Database, document_id: UUID, version_id: UUID) -> EnqueuedRun:
    """Queue the chunking of a version's latest parse.

    Refused, with nothing queued, if the document has no subject (chunks are subject-attributed,
    ADR-0005) or the version has not been parsed. If the same chunking (same parse, same chunker) is
    already queued, running, or done, that run is returned instead. A newer parse, or a newer
    chunker, is different work and queues a new run, leaving the earlier chunks in place.
    """
    with db.transaction() as conn:
        # Locking the document serialises concurrent requests, so two cannot both queue a run.
        source = version_source_service.lock_version_source(conn, document_id, version_id)
        if source.subject_id is None:
            raise AppError(
                "subject_required",
                "Chunking needs a document that is assigned to a subject",
                status_code=409,
            )
        if source.latest_parse is None:
            raise AppError(
                "parse_required",
                "The version must be parsed before it is chunked",
                status_code=409,
            )
        return run_service.enqueue(
            conn,
            stage=STAGE,
            document_version_id=version_id,
            component_name=CHUNK_COMPONENT,
            component_version=CHUNK_VERSION,
            parent_run_id=source.latest_parse.id,
        )


def stage_handler() -> StageHandler:
    """The handler the worker runs for `chunk` runs (given to it by the entry point)."""

    def handle(conn: Connection, run: ProcessingRun) -> None:
        run_chunk(conn, run)

    return handle


def run_chunk(conn: Connection, run: ProcessingRun) -> None:
    """Chunk the parse a run names and store the chunks."""
    if run.component_name != CHUNK_COMPONENT or run.component_version != CHUNK_VERSION:
        # The code no longer has the chunker this run was queued for. Running another one under its
        # name would make the provenance untrue, so the run fails instead.
        raise StageError("component_unavailable", retryable=False)
    parse_run_id = run.parent_run_id
    assert parse_run_id is not None  # noqa: S101  (the database requires a parent for a chunk run)
    # The document row is locked until this transaction ends, and reassignment takes the same lock
    # (and refuses once a chunk run has succeeded), so the chunks and the subject cannot disagree.
    if version_source_service.lock_version_subject(conn, run.document_version_id) is None:
        raise StageError("source_unavailable", retryable=False)
    segments = version_source_service.read_parse_segments_in(conn, parse_run_id)
    rows = [
        ChunkRow(
            segment_id=segment.id,
            start=piece.start,
            end=piece.end,
            text=segment.text[piece.start : piece.end],
        )
        for segment in segments
        for piece in chunker.split(segment.text)
    ]
    chunk_repo.insert_all(
        conn,
        run_id=run.id,
        version_id=run.document_version_id,
        parse_run_id=parse_run_id,
        rows=rows,
    )
    logger.info(
        "chunking completed",
        extra={
            "fields": {
                "run_id": str(run.id),
                "segment_count": len(segments),
                "chunk_count": len(rows),
            }
        },
    )
