"""Parsing a document version: asking for a parse, and doing it when the worker runs it.

Asking is an API action and only queues a `processing_run` (nothing is parsed in the request). The
worker later calls the handler built here, which reads the stored bytes, runs the parser the run
recorded, and writes the segments, all inside the transaction in which the worker marks the run
succeeded. A parse is subject-independent, so it is allowed for an unassigned document (ADR-0005).
"""

import logging
from collections.abc import Mapping
from uuid import UUID

from medatlas.document.client.blob_store import BlobIntegrityError, BlobMissingError, BlobStore
from medatlas.document.repo import document_repo, document_version_repo, segment_repo
from medatlas.document.service.parsers import PARSERS, find_parser, parser_for
from medatlas.document.type.document import MediaType
from medatlas.document.type.segment import Parser, SegmentLimitError, SourceTextError
from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from medatlas.processing.service import run_service
from medatlas.processing.type.run import EnqueuedRun, ProcessingRun, StageError, StageHandler

STAGE = "parse"
logger = logging.getLogger(__name__)


def start_parse(
    db: Database,
    document_id: UUID,
    version_id: UUID,
    *,
    parsers: Mapping[MediaType, Parser] = PARSERS,
) -> EnqueuedRun:
    """Queue a parse of a version with the current parser for its media type.

    If that parser has already parsed the version, or is about to, the existing run is returned and
    nothing is queued: the same parser on the same bytes would give the same segments. A newer
    parser version is a different parse and queues a new run, leaving the earlier segments in place.
    """
    with db.transaction() as conn:
        # Locking the document serialises concurrent requests, so two cannot both queue a run.
        if document_repo.lock(conn, document_id) is None:
            raise AppError("document_not_found", "Document not found", status_code=404)
        version = document_version_repo.get(conn, document_id, version_id)
        if version is None:
            raise AppError(
                "document_version_not_found", "Document version not found", status_code=404
            )
        parser = parser_for(version.media_type, parsers)
        return run_service.enqueue(
            conn,
            stage=STAGE,
            document_version_id=version.id,
            component_name=parser.name,
            component_version=parser.version,
        )


def stage_handler(store: BlobStore, parsers: Mapping[MediaType, Parser] = PARSERS) -> StageHandler:
    """The handler the worker runs for `parse` runs (given to it by the entry point)."""

    def handle(conn: Connection, run: ProcessingRun) -> None:
        run_parse(conn, store, run, parsers)

    return handle


def run_parse(
    conn: Connection,
    store: BlobStore,
    run: ProcessingRun,
    parsers: Mapping[MediaType, Parser] = PARSERS,
) -> None:
    """Parse the version a run names, with the parser the run recorded, and store the segments."""
    parser = find_parser(run.component_name, run.component_version, parsers)
    if parser is None:
        # The code no longer has the parser this run was queued for. Running another one under its
        # name would make the provenance untrue, so the run fails instead.
        raise StageError("component_unavailable", retryable=False)
    version = document_version_repo.get_by_id(conn, run.document_version_id)
    assert version is not None  # noqa: S101  (versions are never deleted; the run refers to one)
    try:
        data = store.read(version.storage_ref, version.content_hash)
        segments = parser.parse(data)
    except (BlobMissingError, BlobIntegrityError, SourceTextError) as error:
        raise StageError("source_unavailable", retryable=False) from error
    except SegmentLimitError as error:
        raise StageError("limit_exceeded", retryable=False) from error
    segment_repo.insert_all(
        conn, document_version_id=version.id, parse_run_id=run.id, segments=segments
    )
    logger.info(
        "parse completed",
        extra={"fields": {"run_id": str(run.id), "segment_count": len(segments)}},
    )
