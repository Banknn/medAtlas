"""Loading a hand-authored synthetic fixture set into the database.

Everything goes through the same services an uploader would use, so fixtures obey every rule real
uploads do (synthetic marker, upload validation, assignment history). The set is recorded as one
`synthetic_batch`, which is also how loading is made idempotent: a set that is already loaded is
left alone.

The whole set is read and validated before anything is written, so a mistake in a fixture file
fails the load up front rather than halfway through.
"""

from pathlib import Path
from uuid import UUID

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import ingestion_service
from medatlas.document.service.upload_validation import validate_upload
from medatlas.document.type.document import UploadedFile
from medatlas.platform.actor import Actor
from medatlas.platform.db import Database
from medatlas.subject.service import subject_service
from medatlas.synthetic.repo import synthetic_batch_repo
from medatlas.synthetic.type.synthetic import FixtureManifest, LoadResult

# backend/fixtures/synthetic, found relative to this file (independent of the working directory).
DEFAULT_FIXTURES_DIR = Path(__file__).resolve().parents[4] / "fixtures" / "synthetic"
_MANIFEST_NAME = "manifest.json"


class FixtureError(Exception):
    """A fixture set is malformed. The message names files and keys only, never their content."""


def load_manifest(directory: Path) -> FixtureManifest:
    return FixtureManifest.model_validate_json((directory / _MANIFEST_NAME).read_text("utf-8"))


def _read_uploads(directory: Path, manifest: FixtureManifest, max_bytes: int) -> list[UploadedFile]:
    """Read every document file and check it with the same validation as a real upload."""
    keys = {subject.key for subject in manifest.subjects}
    uploads: list[UploadedFile] = []
    for document in manifest.documents:
        if document.subject is not None and document.subject not in keys:
            raise FixtureError(f"{document.file}: unknown subject key {document.subject!r}")
        path = directory / document.file
        if not path.is_file():
            raise FixtureError(f"{document.file}: file not found")
        upload = UploadedFile(filename=path.name, content_type=None, data=path.read_bytes())
        validate_upload(upload, max_bytes)
        uploads.append(upload)
    return uploads


def load_fixture_set(
    db: Database,
    store: BlobStore,
    actor: Actor,
    *,
    max_bytes: int,
    directory: Path = DEFAULT_FIXTURES_DIR,
) -> LoadResult:
    manifest = load_manifest(directory)
    uploads = _read_uploads(directory, manifest, max_bytes)

    with db.transaction() as conn:
        existing = synthetic_batch_repo.get_by_label(conn, manifest.label)
        if existing is not None:
            return LoadResult(batch=existing.batch, loaded=False, subjects=0, documents=0)
        batch = synthetic_batch_repo.insert(conn, label=manifest.label, source="hand_authored")

    subject_ids: dict[str, UUID] = {}
    for fixture_subject in manifest.subjects:
        birth_date = fixture_subject.birth_date
        subject = subject_service.create_subject(
            db,
            display_label=fixture_subject.display_label,
            recorded_sex=fixture_subject.recorded_sex,
            birth_date_text=birth_date.value if birth_date else None,
            birth_date_precision=birth_date.precision if birth_date else None,
            synthetic_batch_id=batch.id,
        )
        subject_ids[fixture_subject.key] = subject.id

    for fixture_document, upload in zip(manifest.documents, uploads, strict=True):
        ingestion_service.ingest_new_document(
            db,
            store,
            actor,
            upload=upload,
            max_bytes=max_bytes,
            document_type=fixture_document.document_type,
            source_description=fixture_document.source_description,
            subject_id=subject_ids[fixture_document.subject] if fixture_document.subject else None,
            synthetic_batch_id=batch.id,
            document_date_text=(
                fixture_document.document_date.value if fixture_document.document_date else None
            ),
            document_date_precision=(
                fixture_document.document_date.precision if fixture_document.document_date else None
            ),
        )
    return LoadResult(
        batch=batch,
        loaded=True,
        subjects=len(manifest.subjects),
        documents=len(manifest.documents),
    )
