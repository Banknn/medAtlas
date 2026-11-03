"""Getting a subject's documents ready to be searched, to completion, in this process.

What the worker does for a person's request (parse a version, then chunk its parse), run here for
every document of some subjects until nothing is left to do. The retrieval evaluation uses it so
that it measures the same stages the application runs, not a copy of them; asking for work already
done queues nothing.

By default it runs the `parse` and `chunk` stages and no other. Given an embedder it also queues and
runs the `embed` stage for every chunked version (ADR-0025 D3), so that semantic and hybrid search
have something to search. That is the only way the evaluation reaches the stage; the command passes
the fake, test-only embedder and only for a method that searches by meaning, and it asks its write
guard before it gets here (ADR-0025, sixth addendum).

*The worker loop is the application's own and is not narrowed to this batch, and it is not changed.*
`run_next` claims the oldest queued run of any stage and any subject (`run_repo.claim_next` orders
by `queued_at`), and a run whose stage has no handler in the map it is given is marked failed
(`component_unavailable`, not retryable). `prepare` drains the queue after `start_parse` and after
`start_chunk` with the `parse` and `chunk` handlers only and, with an embedder, once more after
`start_embed` with the `embed` handler added. In a database made for this evaluation nothing older
than the batch is queued. If something older is, a drain that has no `embed` handler claims it
first: an older queued `embed` run (say, from an interrupted earlier command) is marked failed
`component_unavailable` by that drain, and `start_embed` then queues a new one, since a failed run
does not count; an older run of a stage with no handler at all is failed in any drain, as it was
before `embed` was added.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from medatlas.ai.type.embedding import EmbeddingProvider
from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import document_service, parse_service
from medatlas.document.type.document import Document
from medatlas.platform.db import Database
from medatlas.processing.service import worker_service
from medatlas.processing.type.run import Stage, StageHandler
from medatlas.search.service import chunk_service, embed_stage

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


def prepare(
    db: Database,
    store: BlobStore,
    subject_ids: Sequence[UUID],
    *,
    embedder: EmbeddingProvider | None = None,
) -> int:
    """Parse and chunk every document of these subjects, and return how many documents there are.

    With an `embedder` the chunks are also embedded by it, once (a second call queues nothing).
    """
    documents = [d for subject_id in subject_ids for d in _documents_of(db, subject_id)]
    handlers: dict[str, Stage[Any] | StageHandler] = {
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
    if embedder is not None:
        handlers["embed"] = embed_stage.make_stage(embedder)
        for document in documents:
            embed_stage.start_embed(db, document.id, document.latest_version.id, embedder)
        while worker_service.run_next(db, handlers):
            pass
    return len(documents)
