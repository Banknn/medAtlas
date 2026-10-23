"""Helpers for tests of chunking and search: parse and chunk a document with the real services."""

from uuid import UUID

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.type.document import Document
from medatlas.platform.db import Database
from medatlas.processing.service import worker_service
from medatlas.processing.type.run import ProcessingRun, StageHandler
from medatlas.search.service import chunk_service
from medatlas.subject.service import subject_service
from tests.db.processing_helpers import parse_handlers, queue_parse, upload


def make_subject(db: Database, label: str = "SYN-SEARCH") -> UUID:
    return subject_service.create_subject(db, display_label=label).id


def handlers(store: BlobStore) -> dict[str, StageHandler]:
    """The stages the search tests run: the real parser and the real chunker."""
    return {**parse_handlers(store), "chunk": chunk_service.stage_handler()}


def run_worker(db: Database, store: BlobStore) -> None:
    while worker_service.run_next(db, handlers(store)):
        pass


def chunked_document(
    db: Database,
    store: BlobStore,
    subject_id: UUID,
    content: bytes,
    *,
    filename: str = "note.txt",
    document_date: tuple[str, str] | None = None,
) -> tuple[Document, ProcessingRun]:
    """Upload a document for a subject, parse it, chunk it, and return it with its chunk run."""
    document = upload(
        db,
        store,
        content,
        filename=filename,
        subject_id=subject_id,
        document_date=document_date,  # type: ignore[arg-type]
    )
    queue_parse(db, document)
    run_worker(db, store)
    run = chunk_service.start_chunk(db, document.id, document.latest_version.id).run
    run_worker(db, store)
    return document, run


def chunk_texts(db: Database, version_id: UUID) -> list[str]:
    """The chunks of a version, in reading order (the segment's ordinal, then the offset)."""
    with db.transaction() as conn:
        rows = conn.execute(
            """
            SELECT c.text FROM text_chunk AS c JOIN segment AS s ON s.id = c.segment_id
            WHERE c.document_version_id = %s ORDER BY s.ordinal, c.start_offset
            """,
            (version_id,),
        ).fetchall()
    return [row["text"] for row in rows]
