"""Ingesting documents: validate the upload, store the bytes, record the document and version.

Ingestion is synchronous and processes nothing (parsing is M3). A subject is optional; an upload
without one is retained as `unassigned` (ADR-0005). The bytes are stored once, by content hash.
Writing the file happens inside the database transaction; if the transaction then fails, the file
stays behind as an unreferenced, harmless orphan (there is no cleanup yet).
"""

from uuid import UUID

from medatlas.document.client.blob_store import BlobIntegrityError, BlobStore, StoredBlob
from medatlas.document.repo import assignment_repo, document_repo, document_version_repo
from medatlas.document.service import document_service
from medatlas.document.service.document_date import parse_document_date
from medatlas.document.service.upload_validation import ValidatedUpload, validate_upload
from medatlas.document.type.document import Document, IngestedVersion, UploadedFile
from medatlas.platform.actor import Actor
from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from medatlas.subject.service import subject_service
from medatlas.subject.type.partial_date import PartialDate, Precision


def _store(store: BlobStore, upload: ValidatedUpload) -> StoredBlob:
    try:
        return store.put(upload.data)
    except (BlobIntegrityError, OSError) as error:
        raise AppError(
            "storage_unavailable", "The document could not be stored", status_code=500
        ) from error


def _write_version(
    conn: Connection,
    store: BlobStore,
    actor: Actor,
    document_id: UUID,
    upload: ValidatedUpload,
    document_date: PartialDate | None,
) -> IngestedVersion:
    """Add `upload` to a document whose row is already locked by this transaction.

    Bytes the document already has are not stored again, so a date given with them is not applied:
    a version is immutable and keeps the date it was recorded with (ADR-0017).
    """
    existing = document_version_repo.get_by_hash(conn, document_id, upload.sha256)
    if existing is not None:
        return IngestedVersion(version=existing, created=False)  # same bytes: idempotent
    blob = _store(store, upload)
    version = document_version_repo.insert(
        conn,
        document_id=document_id,
        version_number=document_version_repo.next_version_number(conn, document_id),
        content_hash=blob.sha256,
        storage_ref=blob.ref,
        media_type=upload.media_type,
        size_bytes=blob.size_bytes,
        original_filename=upload.filename,
        ingested_by=actor.user_id,
        document_date=document_date,
    )
    return IngestedVersion(version=version, created=True)


def ingest_new_document(
    db: Database,
    store: BlobStore,
    actor: Actor,
    *,
    upload: UploadedFile,
    max_bytes: int,
    document_type: str,
    source_description: str | None = None,
    subject_id: UUID | None = None,
    synthetic_batch_id: UUID | None = None,
    document_date_text: str | None = None,
    document_date_precision: Precision | None = None,
) -> Document:
    """Create a document with its first version.

    Uploading bytes that already exist as another document creates a new document: re-ingesting
    under the correct subject is the documented remedy for a wrong assignment (ADR-0005).
    """
    with db.transaction() as conn:
        return ingest_new_document_in(
            conn,
            store,
            actor,
            upload=upload,
            max_bytes=max_bytes,
            document_type=document_type,
            source_description=source_description,
            subject_id=subject_id,
            synthetic_batch_id=synthetic_batch_id,
            document_date_text=document_date_text,
            document_date_precision=document_date_precision,
        )


def ingest_new_document_in(
    conn: Connection,
    store: BlobStore,
    actor: Actor,
    *,
    upload: UploadedFile,
    max_bytes: int,
    document_type: str,
    source_description: str | None = None,
    subject_id: UUID | None = None,
    synthetic_batch_id: UUID | None = None,
    document_date_text: str | None = None,
    document_date_precision: Precision | None = None,
) -> Document:
    """The same, inside a transaction another service opened (the generator makes a subject and
    its documents in one, so a load that stops leaves whole subjects and no half of one)."""
    checked = validate_upload(upload, max_bytes)
    document_date = parse_document_date(document_date_text, document_date_precision)
    description = (source_description or "").strip() or None
    if subject_id is not None:
        subject_service.ensure_assignable(conn, subject_id, synthetic_batch_id=synthetic_batch_id)
    document_id = document_repo.insert(
        conn,
        subject_id=subject_id,
        subject_state="assigned" if subject_id else "unassigned",
        document_type=document_type,
        source_description=description,
        synthetic_batch_id=synthetic_batch_id,
    )
    _write_version(conn, store, actor, document_id, checked, document_date)
    if subject_id is not None:
        # Every change of ownership, including the first, is in the history (ADR-0005).
        assignment_repo.insert(
            conn,
            document_id=document_id,
            action="assign",
            previous_subject_id=None,
            subject_id=subject_id,
            assigned_by=actor.user_id,
            reason=None,
        )
    return document_service.get_in_transaction(conn, document_id)


def add_version(
    db: Database,
    store: BlobStore,
    actor: Actor,
    document_id: UUID,
    *,
    upload: UploadedFile,
    max_bytes: int,
    document_date_text: str | None = None,
    document_date_precision: Precision | None = None,
) -> IngestedVersion:
    """Add new bytes to a document as its next version.

    Bytes the document already has are not stored again: the existing version is returned with
    `created=False`, which makes repeating an upload safe.

    **A document of an evaluation subject never gets another version** (ADR-0023, D2): the answer
    key of its batch describes the bytes it was made with, so nothing may be added to it, not even
    bytes it already has. The refusal is here, in the service, so it holds for every caller; the
    generator makes the first version through `ingest_new_document_in`, which this does not touch.
    """
    checked = validate_upload(upload, max_bytes)
    document_date = parse_document_date(document_date_text, document_date_precision)
    with db.transaction() as conn:
        state = document_repo.lock(conn, document_id)  # also serialises version numbering
        if state is None:
            raise AppError("document_not_found", "Document not found", status_code=404)
        if (
            state.subject_id is not None
            and subject_service.ensure_exists(conn, state.subject_id).purpose == "evaluation"
        ):
            raise AppError(
                "evaluation_document_immutable",
                "A document of an evaluation subject cannot get a new version",
                status_code=409,
            )
        return _write_version(conn, store, actor, document_id, checked, document_date)
