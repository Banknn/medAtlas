"""Making a generated batch real: its subjects and documents go in through the ordinary services.

The generator (`generator.py`) is pure; this is the part that writes. A batch is one row of
`synthetic_batch` (its provenance, immutable) and then its subjects, each in one transaction with
its documents, through the same services an upload uses (synthetic marker, upload validation,
assignment history). So a load that stops leaves whole subjects and no half of one, and asking for
the same batch again resumes where it stopped: a subject the batch already has (by its label) is
left alone, and a batch that is complete changes nothing.

The answer key is not written anywhere here. It is a pure function of the parameters, so the batch
records only its hash; a pipeline can never read it from a table (ADR-0023, D1).
"""

from uuid import UUID

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import ingestion_service
from medatlas.document.service.upload_validation import validate_upload
from medatlas.document.type.document import UploadedFile
from medatlas.platform.actor import Actor
from medatlas.platform.db import Database
from medatlas.platform.errors import AppError
from medatlas.platform.pagination import Page, PageCursor, build_page, decode_cursor
from medatlas.subject.service import subject_service
from medatlas.synthetic.repo import synthetic_batch_repo
from medatlas.synthetic.service import generator
from medatlas.synthetic.type.generator import (
    GENERATOR,
    GENERATOR_VERSION,
    MAX_SUBJECTS,
    GeneratedSet,
    GenerationError,
    GenerationParameters,
)
from medatlas.synthetic.type.synthetic import BatchSummary, LoadResult


def make_set(parameters: GenerationParameters, *, max_subjects: int = MAX_SUBJECTS) -> GeneratedSet:
    """The set the parameters name, or a 422 that says which parameter is out of range."""
    try:
        parameters.validate(max_subjects=max_subjects)
        return generator.generate(parameters)
    except GenerationError as error:
        raise AppError("generation_failed", str(error), status_code=422) from error


def generate_batch(
    db: Database,
    store: BlobStore,
    actor: Actor,
    parameters: GenerationParameters,
    *,
    max_bytes: int,
    max_subjects: int = MAX_SUBJECTS,
) -> LoadResult:
    """Generate a batch and load it, or finish loading it, or find it already complete."""
    generated = make_set(parameters, max_subjects=max_subjects)
    uploads = [
        UploadedFile(filename=document.file_name, content_type=None, data=document.data)
        for document in generated.documents
    ]
    for (
        upload
    ) in uploads:  # every file passes the checks an upload passes, before anything is written
        validate_upload(upload, max_bytes)
    dataset_hash = generated.dataset_hash

    with db.transaction() as conn:
        batch = synthetic_batch_repo.insert_generated(
            conn,
            parameters,
            generator=GENERATOR,
            generator_version=GENERATOR_VERSION,
            dataset_hash=dataset_hash,
        )
        created = batch is not None
        if batch is None:
            existing = synthetic_batch_repo.get_by_label(conn, parameters.label)
            assert existing is not None  # noqa: S101  (the insert found it by this label)
            batch = existing.batch
        if batch.dataset_hash != dataset_hash:
            # The same label, version, and parameters made another set: the generator changed
            # without a new version. Adding subjects to the batch would mix two sets.
            raise AppError(
                "dataset_changed",
                "The generator no longer makes the set this batch was made from",
                status_code=409,
            )

    made_subjects = made_documents = 0
    for subject in generated.subjects:
        with db.transaction() as conn:
            synthetic_batch_repo.lock(conn, batch.id)  # two loads of one batch queue up here
            if subject_service.exists_in_batch(conn, batch.id, subject.display_label):
                continue
            row = subject_service.create_subject_in(
                conn,
                display_label=subject.display_label,
                recorded_sex=subject.recorded_sex,
                birth_date_text=subject.birth_date_text,
                birth_date_precision=subject.birth_date_precision,
                synthetic_batch_id=batch.id,
                purpose=parameters.purpose,
            )
            made_subjects += 1
            for document, upload in zip(generated.documents, uploads, strict=True):
                if document.subject_index != subject.index:
                    continue
                recorded = document.golden.document_date
                ingestion_service.ingest_new_document_in(
                    conn,
                    store,
                    actor,
                    upload=upload,
                    max_bytes=max_bytes,
                    document_type=document.document_type,
                    source_description=document.source_description,
                    subject_id=row.id,
                    synthetic_batch_id=batch.id,
                    document_date_text=recorded.value if recorded else None,
                    document_date_precision=recorded.precision if recorded else None,
                )
                made_documents += 1
    return LoadResult(
        batch=batch,
        loaded=created or made_subjects > 0,
        subjects=made_subjects,
        documents=made_documents,
    )


def get_batch(db: Database, batch_id: UUID) -> BatchSummary:
    with db.transaction() as conn:
        found = synthetic_batch_repo.get(conn, batch_id)
    if found is None:
        raise AppError("batch_not_found", "Batch not found", status_code=404)
    return found


def list_batches(db: Database, limit: int, cursor: str | None) -> Page[BatchSummary]:
    after = decode_cursor(cursor) if cursor else None
    with db.transaction() as conn:
        rows = synthetic_batch_repo.list_page(conn, limit, after)
    return build_page(
        rows, limit, lambda s: PageCursor(created_at=s.batch.created_at, id=s.batch.id)
    )
