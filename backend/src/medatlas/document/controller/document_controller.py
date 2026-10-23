"""HTTP boundary for documents, versions, original downloads, and subject assignment.

Controllers parse the request, call one service function, and map the result to a response type.
File bytes are read here only to hand them to the service; every rule about them lives there.
"""

from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile

from medatlas.document.client.blob_store import BlobStore
from medatlas.document.service import (
    assignment_service,
    document_service,
    ingestion_service,
    parse_service,
    segment_service,
)
from medatlas.document.type.document import (
    AssignmentListResponse,
    AssignmentResponse,
    CreateAssignmentRequest,
    Document,
    DocumentAssignment,
    DocumentPageResponse,
    DocumentResponse,
    DocumentType,
    DocumentVersion,
    DocumentVersionListResponse,
    DocumentVersionResponse,
    SubjectState,
    UploadedFile,
)
from medatlas.document.type.segment import Segment, SegmentPageResponse, SegmentResponse
from medatlas.platform.actor import Actor, get_actor
from medatlas.platform.config import Settings
from medatlas.platform.db import Database
from medatlas.platform.deps import get_database, get_settings
from medatlas.platform.errors import problem_responses
from medatlas.platform.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from medatlas.platform.purpose import PURPOSE_FILTER_HELP, SubjectPurposeFilter
from medatlas.processing.type.run import ProcessingRunResponse
from medatlas.subject.type.partial_date import Precision
from medatlas.subject.type.subject import PartialDateModel

DEFAULT_SEGMENT_PAGE_SIZE = 200
MAX_SEGMENT_PAGE_SIZE = 500

router = APIRouter(prefix="/documents", tags=["documents"], responses=problem_responses(422))

UPLOAD_ERRORS = problem_responses(404, 413, 415, 500)

DOCUMENT_DATE_HELP = (
    "Optional. The date of the document as the uploader records it, as YYYY, YYYY-MM, or "
    "YYYY-MM-DD matching `document_date_precision`. It is not verified, and it is the only anchor "
    'for resolving relative times such as "two weeks ago".'
)


def get_blob_store(request: Request) -> BlobStore:
    store: BlobStore = request.app.state.blob_store
    return store


def _version_response(version: DocumentVersion) -> DocumentVersionResponse:
    return DocumentVersionResponse(
        id=version.id,
        document_id=version.document_id,
        version_number=version.version_number,
        content_hash=version.content_hash,
        media_type=version.media_type,
        size_bytes=version.size_bytes,
        original_filename=version.original_filename,
        ingested_at=version.ingested_at,
        ingested_by=version.ingested_by,
        document_date=(
            PartialDateModel(
                value=version.document_date.to_text(), precision=version.document_date.precision
            )
            if version.document_date
            else None
        ),
    )


def _document_response(document: Document) -> DocumentResponse:
    return DocumentResponse(
        id=document.id,
        subject_id=document.subject_id,
        subject_display_label=document.subject_display_label,
        subject_state=document.subject_state,
        document_type=document.document_type,
        source_description=document.source_description,
        is_synthetic=document.is_synthetic,
        synthetic_batch_id=document.synthetic_batch_id,
        created_at=document.created_at,
        version_count=document.version_count,
        latest_version=_version_response(document.latest_version),
    )


def _assignment_response(assignment: DocumentAssignment) -> AssignmentResponse:
    return AssignmentResponse(
        id=assignment.id,
        document_id=assignment.document_id,
        action=assignment.action,
        previous_subject_id=assignment.previous_subject_id,
        previous_subject_display_label=assignment.previous_subject_display_label,
        subject_id=assignment.subject_id,
        subject_display_label=assignment.subject_display_label,
        assigned_by=assignment.assigned_by,
        assigned_at=assignment.assigned_at,
        reason=assignment.reason,
    )


def _segment_response(segment: Segment) -> SegmentResponse:
    return SegmentResponse(
        id=segment.id,
        kind=segment.kind,
        ordinal=segment.ordinal,
        path=segment.path,
        parent_id=segment.parent_id,
        text=segment.text,
    )


def _read_upload(file: UploadFile, settings: Settings) -> UploadedFile:
    # One byte past the limit is enough for the service to see that the file is too large, without
    # reading an arbitrarily large file into memory.
    data = file.file.read(settings.max_upload_bytes + 1)
    return UploadedFile(filename=file.filename, content_type=file.content_type, data=data)


def _content_disposition(filename: str) -> str:
    """An attachment header that is safe for any filename (RFC 6266 / RFC 5987)."""
    ascii_name = filename.encode("ascii", "replace").decode("ascii")
    ascii_name = ascii_name.replace("?", "_").replace('"', "_").replace("\\", "_")
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename, safe='')}"


@router.post(
    "",
    operation_id="uploadDocument",
    summary="Upload a document (its first version); the subject is optional",
    status_code=201,
    response_model=DocumentResponse,
    responses={**UPLOAD_ERRORS, **problem_responses(409)},
)
def upload_document(
    file: Annotated[UploadFile, File(description="The original file (UTF-8 text or Markdown)")],
    db: Annotated[Database, Depends(get_database)],
    store: Annotated[BlobStore, Depends(get_blob_store)],
    settings: Annotated[Settings, Depends(get_settings)],
    actor: Annotated[Actor, Depends(get_actor)],
    document_type: Annotated[DocumentType, Form()] = "other",
    subject_id: Annotated[UUID | None, Form()] = None,
    source_description: Annotated[str | None, Form(max_length=500)] = None,
    document_date: Annotated[
        str | None, Form(max_length=10, description=DOCUMENT_DATE_HELP)
    ] = None,
    document_date_precision: Annotated[Precision | None, Form()] = None,
) -> DocumentResponse:
    document = ingestion_service.ingest_new_document(
        db,
        store,
        actor,
        upload=_read_upload(file, settings),
        max_bytes=settings.max_upload_bytes,
        document_type=document_type,
        source_description=source_description,
        subject_id=subject_id,
        document_date_text=document_date,
        document_date_precision=document_date_precision,
    )
    return _document_response(document)


@router.get(
    "",
    operation_id="listDocuments",
    summary="List documents, newest first",
    description=(
        "The documents of research subjects, and those with no subject, unless `purpose` says "
        "otherwise. Naming a subject lists that subject's documents, whatever its purpose."
    ),
    response_model=DocumentPageResponse,
)
def list_documents(
    db: Annotated[Database, Depends(get_database)],
    subject_id: UUID | None = None,
    subject_state: SubjectState | None = None,
    purpose: Annotated[SubjectPurposeFilter, Query(description=PURPOSE_FILTER_HELP)] = "research",
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    cursor: str | None = None,
) -> DocumentPageResponse:
    page = document_service.list_documents(
        db,
        limit=limit,
        cursor=cursor,
        subject_id=subject_id,
        subject_state=subject_state,
        purpose=purpose,
    )
    return DocumentPageResponse(
        items=[_document_response(document) for document in page.items],
        next_cursor=page.next_cursor,
    )


@router.get(
    "/{document_id}",
    operation_id="getDocument",
    summary="Get one document",
    response_model=DocumentResponse,
    responses=problem_responses(404),
)
def get_document(
    document_id: UUID, db: Annotated[Database, Depends(get_database)]
) -> DocumentResponse:
    return _document_response(document_service.get_document(db, document_id))


@router.post(
    "/{document_id}/versions",
    operation_id="uploadDocumentVersion",
    summary="Add new bytes to a document as its next version",
    description=(
        "Returns 201 with the new version. If the document already has these exact bytes, "
        "nothing is stored and the existing version is returned with 200, with the document date "
        "it already has (a version is immutable, so a date sent now is not applied). A document "
        "of an evaluation subject never gets another version, whatever the bytes: `409` "
        "`evaluation_document_immutable`."
    ),
    status_code=201,
    response_model=DocumentVersionResponse,
    responses={
        **UPLOAD_ERRORS,
        **problem_responses(409),
        200: {"model": DocumentVersionResponse, "description": "These bytes were already stored"},
    },
)
def upload_document_version(
    document_id: UUID,
    file: Annotated[UploadFile, File(description="The new bytes (UTF-8 text or Markdown)")],
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    store: Annotated[BlobStore, Depends(get_blob_store)],
    settings: Annotated[Settings, Depends(get_settings)],
    actor: Annotated[Actor, Depends(get_actor)],
    document_date: Annotated[
        str | None, Form(max_length=10, description=DOCUMENT_DATE_HELP)
    ] = None,
    document_date_precision: Annotated[Precision | None, Form()] = None,
) -> DocumentVersionResponse:
    result = ingestion_service.add_version(
        db,
        store,
        actor,
        document_id,
        upload=_read_upload(file, settings),
        max_bytes=settings.max_upload_bytes,
        document_date_text=document_date,
        document_date_precision=document_date_precision,
    )
    if not result.created:
        response.status_code = 200
    return _version_response(result.version)


@router.get(
    "/{document_id}/versions",
    operation_id="listDocumentVersions",
    summary="List a document's versions, oldest first",
    response_model=DocumentVersionListResponse,
    responses=problem_responses(404),
)
def list_document_versions(
    document_id: UUID, db: Annotated[Database, Depends(get_database)]
) -> DocumentVersionListResponse:
    versions = document_service.list_versions(db, document_id)
    return DocumentVersionListResponse(items=[_version_response(v) for v in versions])


@router.get(
    "/{document_id}/versions/{version_id}",
    operation_id="getDocumentVersion",
    summary="Get one version's metadata",
    response_model=DocumentVersionResponse,
    responses=problem_responses(404),
)
def get_document_version(
    document_id: UUID, version_id: UUID, db: Annotated[Database, Depends(get_database)]
) -> DocumentVersionResponse:
    return _version_response(document_service.get_version(db, document_id, version_id))


@router.get(
    "/{document_id}/versions/{version_id}/content",
    operation_id="downloadDocumentVersion",
    summary="Download the original bytes of a version",
    description=(
        "The bytes are verified against the hash recorded at ingestion before they are sent."
    ),
    response_class=Response,
    responses={
        **problem_responses(404, 500),
        200: {
            "description": "The original file, exactly as uploaded",
            "content": {
                "text/plain": {"schema": {"type": "string", "format": "binary"}},
                "text/markdown": {"schema": {"type": "string", "format": "binary"}},
            },
        },
    },
)
def download_document_version(
    document_id: UUID,
    version_id: UUID,
    db: Annotated[Database, Depends(get_database)],
    store: Annotated[BlobStore, Depends(get_blob_store)],
) -> Response:
    version, data = document_service.read_version_content(db, store, document_id, version_id)
    return Response(
        content=data,
        media_type=version.media_type,
        headers={
            "Content-Disposition": _content_disposition(version.original_filename),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",  # medical content: never cached
        },
    )


@router.post(
    "/{document_id}/versions/{version_id}/parse",
    operation_id="startDocumentVersionParse",
    summary="Parse a version into sections and paragraphs (in the background)",
    description=(
        "Queues a parse and returns the run with 202; the worker does the parsing, so poll the run "
        "(`getProcessingRun`). If this version is already queued, running, or parsed with the "
        "current parser, that run is returned instead and nothing is queued: with 202 while it is "
        "unfinished and 200 once it has succeeded. A newer parser version queues a new run and "
        "keeps the segments of the earlier one."
    ),
    status_code=202,
    response_model=ProcessingRunResponse,
    responses={
        **problem_responses(404),
        200: {"model": ProcessingRunResponse, "description": "Already parsed with this parser"},
    },
)
def start_document_version_parse(
    document_id: UUID,
    version_id: UUID,
    response: Response,
    db: Annotated[Database, Depends(get_database)],
) -> ProcessingRunResponse:
    started = parse_service.start_parse(db, document_id, version_id)
    if started.run.status == "succeeded":
        response.status_code = 200
    return ProcessingRunResponse.from_run(started.run)


@router.get(
    "/{document_id}/versions/{version_id}/segments",
    operation_id="listDocumentVersionSegments",
    summary="The sections and paragraphs of a parsed version, in reading order",
    description=(
        "Segments of the latest successful parse, or of the parse named by `parse_run_id`. The "
        "response says which run produced them. Their text is document content."
    ),
    response_model=SegmentPageResponse,
    responses=problem_responses(404),
)
def list_document_version_segments(
    document_id: UUID,
    version_id: UUID,
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    parse_run_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_SEGMENT_PAGE_SIZE)] = DEFAULT_SEGMENT_PAGE_SIZE,
    cursor: str | None = None,
) -> SegmentPageResponse:
    page = segment_service.list_segments(
        db, document_id, version_id, parse_run_id=parse_run_id, limit=limit, cursor=cursor
    )
    response.headers["Cache-Control"] = "private, no-store"  # medical content: never cached
    return SegmentPageResponse(
        parse_run=ProcessingRunResponse.from_run(page.run),
        items=[_segment_response(segment) for segment in page.items],
        next_cursor=page.next_cursor,
    )


@router.post(
    "/{document_id}/assignments",
    operation_id="createDocumentAssignment",
    summary="Assign or reassign a document to a subject",
    description=(
        "An explicit user action, recorded in the document's append-only history. `assign` is for "
        "a document with no subject; `reassign` is for one that has a subject and needs a reason."
    ),
    status_code=201,
    response_model=AssignmentResponse,
    responses=problem_responses(404, 409),
)
def create_document_assignment(
    document_id: UUID,
    body: CreateAssignmentRequest,
    db: Annotated[Database, Depends(get_database)],
    actor: Annotated[Actor, Depends(get_actor)],
) -> AssignmentResponse:
    assignment = assignment_service.create_assignment(
        db,
        actor,
        document_id,
        action=body.action,
        subject_id=body.subject_id,
        reason=body.reason,
    )
    return _assignment_response(assignment)


@router.get(
    "/{document_id}/assignments",
    operation_id="listDocumentAssignments",
    summary="A document's subject-assignment history, oldest first",
    response_model=AssignmentListResponse,
    responses=problem_responses(404),
)
def list_document_assignments(
    document_id: UUID, db: Annotated[Database, Depends(get_database)]
) -> AssignmentListResponse:
    assignments = document_service.list_assignments(db, document_id)
    return AssignmentListResponse(items=[_assignment_response(a) for a in assignments])
