"""Types for the document module: domain models, request and response shapes, and value objects."""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, StringConstraints

from medatlas.subject.type.partial_date import PartialDate
from medatlas.subject.type.subject import PartialDateModel

DocumentType = Literal["discharge_summary", "lab_report", "note", "letter", "other"]
SubjectState = Literal["unassigned", "assigned"]
MediaType = Literal["text/plain", "text/markdown"]
AssignmentAction = Literal["assign", "reassign"]


@dataclass(frozen=True)
class UploadedFile:
    """What the HTTP boundary received: untrusted bytes plus whatever the client claimed."""

    filename: str | None
    content_type: str | None
    data: bytes


@dataclass(frozen=True)
class DocumentVersion:
    """One immutable set of bytes for a document. A "new version" is new bytes, never an edit."""

    id: UUID
    document_id: UUID
    version_number: int
    content_hash: str
    storage_ref: str
    media_type: MediaType
    size_bytes: int
    original_filename: str
    ingested_at: datetime
    ingested_by: UUID
    # As recorded by the uploader, with its precision; None when none was recorded. Never inferred.
    document_date: PartialDate | None = None


@dataclass(frozen=True)
class Document:
    """The logical identity of a source artifact. A subject is optional (ADR-0005)."""

    id: UUID
    subject_id: UUID | None
    subject_state: SubjectState
    document_type: DocumentType
    source_description: str | None
    is_synthetic: bool
    synthetic_batch_id: UUID | None
    created_at: datetime
    version_count: int
    latest_version: DocumentVersion
    subject_display_label: str | None = None


@dataclass(frozen=True)
class DocumentLock:
    """The assignment-relevant state of a document row held under a lock inside a transaction."""

    id: UUID
    subject_id: UUID | None
    subject_state: SubjectState


@dataclass(frozen=True)
class DocumentAssignment:
    """One entry in a document's append-only subject-assignment history."""

    id: UUID
    document_id: UUID
    action: AssignmentAction
    previous_subject_id: UUID | None
    subject_id: UUID
    assigned_by: UUID
    assigned_at: datetime
    reason: str | None
    subject_display_label: str | None = None
    previous_subject_display_label: str | None = None


@dataclass(frozen=True)
class IngestedVersion:
    """Result of adding bytes to an existing document: `created` is False for a repeat upload."""

    version: DocumentVersion
    created: bool


class DocumentVersionResponse(BaseModel):
    """A version as the API shows it. The storage reference is internal and never exposed."""

    id: UUID
    document_id: UUID
    version_number: int
    content_hash: str
    media_type: MediaType
    size_bytes: int
    original_filename: str
    ingested_at: datetime
    ingested_by: UUID
    document_date: PartialDateModel | None


class DocumentResponse(BaseModel):
    id: UUID
    subject_id: UUID | None
    subject_display_label: str | None
    subject_state: SubjectState
    document_type: DocumentType
    source_description: str | None
    is_synthetic: bool
    synthetic_batch_id: UUID | None
    created_at: datetime
    version_count: int
    latest_version: DocumentVersionResponse


class DocumentPageResponse(BaseModel):
    items: list[DocumentResponse]
    next_cursor: str | None


class DocumentVersionListResponse(BaseModel):
    items: list[DocumentVersionResponse]


class CreateAssignmentRequest(BaseModel):
    """An explicit user action. `reassign` needs a reason; nothing here is ever inferred."""

    action: AssignmentAction
    subject_id: UUID
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None


class AssignmentResponse(BaseModel):
    id: UUID
    document_id: UUID
    action: AssignmentAction
    previous_subject_id: UUID | None
    previous_subject_display_label: str | None
    subject_id: UUID
    subject_display_label: str | None
    assigned_by: UUID
    assigned_at: datetime
    reason: str | None


class AssignmentListResponse(BaseModel):
    items: list[AssignmentResponse]
