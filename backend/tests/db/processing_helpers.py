"""Helpers for tests that run the real services: upload, queue a parse, run the worker."""

from collections.abc import Mapping
from uuid import UUID

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import ingestion_service, parse_service
from medatlas.document.service.parsers import PARSERS
from medatlas.document.type.document import Document, MediaType, UploadedFile
from medatlas.document.type.segment import Parser
from medatlas.platform.actor import get_actor
from medatlas.platform.db import Database
from medatlas.processing.service import run_service
from medatlas.processing.type.run import ProcessingRun, StageHandler

UPLOAD_LIMIT = 10_000_000


def upload(
    db: Database,
    store: BlobStore,
    content: bytes = b"First paragraph.\n\nSecond paragraph.",
    filename: str = "note.txt",
    subject_id: UUID | None = None,
) -> Document:
    return ingestion_service.ingest_new_document(
        db,
        store,
        get_actor(),
        upload=UploadedFile(filename=filename, content_type=None, data=content),
        max_bytes=UPLOAD_LIMIT,
        document_type="note",
        subject_id=subject_id,
    )


def queue_parse(
    db: Database, document: Document, parsers: Mapping[MediaType, Parser] = PARSERS
) -> ProcessingRun:
    return parse_service.start_parse(
        db, document.id, document.latest_version.id, parsers=parsers
    ).run


def parse_handlers(
    store: BlobStore, parsers: Mapping[MediaType, Parser] = PARSERS
) -> dict[str, StageHandler]:
    return {"parse": parse_service.stage_handler(store, parsers)}


def runs_of(db: Database, version_id: UUID) -> list[ProcessingRun]:
    """Every run of a version, oldest first."""
    page = run_service.list_runs(
        db, limit=100, cursor=None, document_version_id=version_id, stage=None
    )
    return list(reversed(page.items))


def segment_paths(db: Database, run_id: UUID) -> list[str]:
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT path FROM segment WHERE parse_run_id = %s ORDER BY ordinal", (run_id,)
        ).fetchall()
    return [row["path"] for row in rows]
