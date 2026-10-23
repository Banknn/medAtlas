"""What a later stage needs to know about a version before it works on it.

Extraction reads a version's subject and its latest parse. It is another module, so it asks here
instead of reaching into the document tables: the document module owns documents, versions, and
segments (docs/ARCHITECTURE.md section 3.3).
"""

from dataclasses import dataclass
from uuid import UUID

from medatlas.document.repo import document_repo, document_version_repo, segment_repo
from medatlas.document.service.parse_service import STAGE
from medatlas.document.type.segment import Segment
from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from medatlas.processing.service import run_service
from medatlas.processing.type.run import ProcessingRun
from medatlas.subject.type.partial_date import PartialDate

_PAGE = 500


@dataclass(frozen=True)
class VersionSource:
    """A version, the subject it belongs to (if assigned), and its latest successful parse."""

    document_id: UUID
    version_id: UUID
    subject_id: UUID | None
    latest_parse: ProcessingRun | None
    # As the uploader recorded it, or None. The only anchor for a relative time (ADR-0017).
    document_date: PartialDate | None = None


def _not_found() -> AppError:
    return AppError("document_version_not_found", "Document version not found", status_code=404)


def lock_version_source(conn: Connection, document_id: UUID, version_id: UUID) -> VersionSource:
    """Describe a version and lock its document row, so concurrent requests for it queue up.

    Used by a request that queues work, inside its transaction, so two requests cannot both decide
    to queue the same run (the same technique as asking for a parse).
    """
    lock = document_repo.lock(conn, document_id)
    if lock is None:
        raise AppError("document_not_found", "Document not found", status_code=404)
    version = document_version_repo.get(conn, document_id, version_id)
    if version is None:
        raise _not_found()
    parse = run_service.latest_succeeded(conn, stage=STAGE, document_version_id=version_id)
    return VersionSource(
        document_id=document_id,
        version_id=version_id,
        subject_id=lock.subject_id,
        latest_parse=parse,
        document_date=version.document_date,
    )


def lock_version_subject(conn: Connection, version_id: UUID) -> UUID | None:
    """Lock a version's document row and return its subject now (None if unassigned).

    A stage that stores subject-attributed data calls this in the transaction that stores it, so a
    reassignment cannot slip in between its last read and its write (reassignment takes the same
    lock and refuses once facts exist, ADR-0005).
    """
    version = document_version_repo.get_by_id(conn, version_id)
    if version is None:
        raise _not_found()
    lock = document_repo.lock(conn, version.document_id)
    if lock is None:
        raise AppError("document_not_found", "Document not found", status_code=404)
    return lock.subject_id


def get_version_source(db: Database, version_id: UUID) -> VersionSource:
    """Describe a version by its id alone (no lock), for a stage that is already running."""
    with db.transaction() as conn:
        version = document_version_repo.get_by_id(conn, version_id)
        if version is None:
            raise _not_found()
        document = document_repo.get(conn, version.document_id)
        assert document is not None  # noqa: S101  (a version always has its document)
        parse = run_service.latest_succeeded(conn, stage=STAGE, document_version_id=version_id)
    return VersionSource(
        document_id=document.id,
        version_id=version_id,
        subject_id=document.subject_id,
        latest_parse=parse,
        document_date=version.document_date,
    )


def read_parse_segments_in(conn: Connection, parse_run_id: UUID) -> list[Segment]:
    """Every segment of one parse, in reading order, inside a transaction the caller opened.

    A stage that reads its input and writes its output in the worker's one transaction (the
    `chunk` stage) uses this. A parse is immutable, so the answer is stable.
    """
    segments: list[Segment] = []
    after = 0
    while True:
        page = segment_repo.list_page(
            conn, parse_run_id=parse_run_id, after_ordinal=after, limit=_PAGE
        )
        segments.extend(page)
        if len(page) < _PAGE:
            return segments
        after = page[-1].ordinal


def read_parse_segments(db: Database, parse_run_id: UUID) -> list[Segment]:
    """Every segment of one parse, in reading order. A parse is immutable, so this is stable."""
    with db.transaction() as conn:
        return read_parse_segments_in(conn, parse_run_id)
