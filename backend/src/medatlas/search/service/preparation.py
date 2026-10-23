"""Getting a subject's documents ready to be searched, to completion, in this process.

What the worker does for a person's request (parse a version, then chunk its parse), run here for
every document of some subjects until nothing is left to do. The retrieval evaluation uses it so
that it measures the same stages the application runs, not a copy of them; asking for work already
done queues nothing.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import document_service, parse_service
from medatlas.document.type.document import Document
from medatlas.platform.db import Database
from medatlas.processing.service import worker_service
from medatlas.processing.type.run import StageHandler
from medatlas.search.service import chunk_service

_PAGE = 100


@dataclass(frozen=True)
class StoredVersion:
    """A document version a subject has, and the hash of its bytes (so a caller can tell which)."""

    version_id: UUID
    content_hash: str


def _documents_of(db: Database, subject_id: UUID) -> list[Document]:
    found: list[Document] = []
    cursor: str | None = None
    while True:
        page = document_service.list_documents(
            db, limit=_PAGE, cursor=cursor, subject_id=subject_id, subject_state=None, purpose="all"
        )
        found.extend(page.items)
        if page.next_cursor is None:
            return found
        cursor = page.next_cursor


def stored_versions(db: Database, subject_ids: Sequence[UUID]) -> list[StoredVersion]:
    """The latest version of every document of these subjects."""
    return [
        StoredVersion(document.latest_version.id, document.latest_version.content_hash)
        for subject_id in subject_ids
        for document in _documents_of(db, subject_id)
    ]


def prepare(db: Database, store: BlobStore, subject_ids: Sequence[UUID]) -> int:
    """Parse and chunk every document of these subjects, and return how many documents there are."""
    documents = [d for subject_id in subject_ids for d in _documents_of(db, subject_id)]
    handlers: dict[str, StageHandler] = {
        "parse": parse_service.stage_handler(store),
        "chunk": chunk_service.stage_handler(),
    }
    for document in documents:
        parse_service.start_parse(db, document.id, document.latest_version.id)
    while worker_service.run_next(db, handlers):
        pass
    for document in documents:
        chunk_service.start_chunk(db, document.id, document.latest_version.id)
    while worker_service.run_next(db, handlers):
        pass
    return len(documents)
