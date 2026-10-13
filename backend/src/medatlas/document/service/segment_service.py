"""Reading the segments of a parsed document version.

"Current" means the most recently finished successful parse run. An older parse stays readable by
naming its run: a new parser version adds a new set of segments and never replaces the old one.
"""

from uuid import UUID

from medatlas.document.repo import document_version_repo, segment_repo
from medatlas.document.service.parse_service import STAGE
from medatlas.document.type.segment import SegmentPage
from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from medatlas.processing.service import run_service
from medatlas.processing.type.run import ProcessingRun


def _decode_cursor(cursor: str | None) -> int:
    """The cursor is the ordinal of the last segment already seen; no cursor means the start."""
    if cursor is None:
        return 0
    if not cursor.isascii() or not cursor.isdigit():
        raise AppError("invalid_cursor", "Invalid page cursor", status_code=422)
    return int(cursor)


def _parse_run(conn: Connection, version_id: UUID, parse_run_id: UUID | None) -> ProcessingRun:
    if parse_run_id is None:
        run = run_service.latest_succeeded(conn, stage=STAGE, document_version_id=version_id)
    else:
        run = run_service.find_run_in_transaction(conn, parse_run_id)
        if run is not None and (run.document_version_id, run.stage, run.status) != (
            version_id,
            STAGE,
            "succeeded",
        ):
            run = None  # a run of another version or stage is not a parse of this one
    if run is None:
        raise AppError("parse_not_found", "No successful parse of this version", status_code=404)
    return run


def list_segments(
    db: Database,
    document_id: UUID,
    version_id: UUID,
    *,
    parse_run_id: UUID | None,
    limit: int,
    cursor: str | None,
) -> SegmentPage:
    """One page of a parse's segments in reading order, with the run that produced them."""
    after_ordinal = _decode_cursor(cursor)
    with db.transaction() as conn:
        version = document_version_repo.get(conn, document_id, version_id)
        if version is None:
            raise AppError(
                "document_version_not_found", "Document version not found", status_code=404
            )
        run = _parse_run(conn, version.id, parse_run_id)
        rows = segment_repo.list_page(
            conn, parse_run_id=run.id, after_ordinal=after_ordinal, limit=limit + 1
        )
    items = rows[:limit]
    next_cursor = str(items[-1].ordinal) if len(rows) > limit else None
    return SegmentPage(run=run, items=items, next_cursor=next_cursor)
