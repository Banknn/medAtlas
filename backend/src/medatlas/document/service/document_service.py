"""Reading documents, versions, and assignment history, and returning original bytes.

Functions that take a `Database` open their own transaction. `get_in_transaction` is for the other
services of this module, which call it inside a transaction they already opened.
"""

import logging
from dataclasses import replace
from uuid import UUID

from medatlas.document.client.blob_store import BlobIntegrityError, BlobMissingError, BlobStore
from medatlas.document.repo import assignment_repo, document_repo, document_version_repo
from medatlas.document.type.document import Document, DocumentAssignment, DocumentVersion
from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from medatlas.platform.pagination import Page, PageCursor, build_page, decode_cursor
from medatlas.subject.service import subject_service

logger = logging.getLogger(__name__)


def _not_found() -> AppError:
    return AppError("document_not_found", "Document not found", status_code=404)


def _with_subject_labels(conn: Connection, documents: list[Document]) -> list[Document]:
    """Show each assigned document's subject by label. The subject module owns the labels."""
    subject_ids = list({d.subject_id for d in documents if d.subject_id is not None})
    labels = subject_service.display_labels(conn, subject_ids)
    return [
        replace(d, subject_display_label=labels.get(d.subject_id)) if d.subject_id else d
        for d in documents
    ]


def with_assignment_labels(
    conn: Connection, assignments: list[DocumentAssignment]
) -> list[DocumentAssignment]:
    """Show each assignment's subjects by label. The subject module owns the labels."""
    subject_ids = {a.subject_id for a in assignments}
    subject_ids |= {a.previous_subject_id for a in assignments if a.previous_subject_id}
    labels = subject_service.display_labels(conn, list(subject_ids))
    return [
        replace(
            a,
            subject_display_label=labels.get(a.subject_id),
            previous_subject_display_label=(
                labels.get(a.previous_subject_id) if a.previous_subject_id else None
            ),
        )
        for a in assignments
    ]


def get_in_transaction(conn: Connection, document_id: UUID) -> Document:
    document = document_repo.get(conn, document_id)
    if document is None:
        raise _not_found()
    return _with_subject_labels(conn, [document])[0]


def get_document(db: Database, document_id: UUID) -> Document:
    with db.transaction() as conn:
        return get_in_transaction(conn, document_id)


def list_documents(
    db: Database,
    *,
    limit: int,
    cursor: str | None,
    subject_id: UUID | None,
    subject_state: str | None,
    purpose: str = "research",
) -> Page[Document]:
    """A page of documents. Those of evaluation subjects are left out unless asked (ADR-0023, D2);
    naming a subject lists that subject's documents whatever its purpose."""
    after = decode_cursor(cursor) if cursor else None
    if subject_id is not None:
        purpose = "all"
    with db.transaction() as conn:
        rows = document_repo.list_page(
            conn,
            limit=limit,
            after=after,
            subject_id=subject_id,
            subject_state=subject_state,
            purpose=purpose,
        )
        documents = _with_subject_labels(conn, rows)
    return build_page(documents, limit, lambda d: PageCursor(created_at=d.created_at, id=d.id))


def list_versions(db: Database, document_id: UUID) -> list[DocumentVersion]:
    with db.transaction() as conn:
        if not document_repo.exists(conn, document_id):
            raise _not_found()
        return document_version_repo.list_for_document(conn, document_id)


def get_version(db: Database, document_id: UUID, version_id: UUID) -> DocumentVersion:
    with db.transaction() as conn:
        version = document_version_repo.get(conn, document_id, version_id)
    if version is None:
        raise AppError("document_version_not_found", "Document version not found", status_code=404)
    return version


def read_version_content(
    db: Database, store: BlobStore, document_id: UUID, version_id: UUID
) -> tuple[DocumentVersion, bytes]:
    """The original bytes of a version, verified against the hash recorded when it was ingested."""
    version = get_version(db, document_id, version_id)
    try:
        return version, store.read(version.storage_ref, version.content_hash)
    except (BlobMissingError, BlobIntegrityError) as error:
        # Identifiers only, never content or file names (docs/ARCHITECTURE.md section 10).
        logger.error(
            "stored document content failed verification",
            extra={
                "fields": {
                    "document_version_id": str(version.id),
                    "reason": type(error).__name__,
                }
            },
        )
        raise AppError(
            "stored_content_unavailable",
            "The stored document could not be verified",
            status_code=500,
        ) from error


def list_assignments(db: Database, document_id: UUID) -> list[DocumentAssignment]:
    with db.transaction() as conn:
        if not document_repo.exists(conn, document_id):
            raise _not_found()
        assignments = assignment_repo.list_for_document(conn, document_id)
        return with_assignment_labels(conn, assignments)
