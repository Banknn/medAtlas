"""Types for the synthetic module: batches of synthetic data and the fixture-set manifest."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from medatlas.document.type.document import DocumentType
from medatlas.subject.type.partial_date import Precision
from medatlas.subject.type.subject import RecordedSex
from medatlas.synthetic.type.generator import (
    API_MAX_DOCUMENTS_PER_SUBJECT,
    API_MAX_SUBJECTS,
)

BatchSource = Literal["hand_authored", "generated"]
BatchPurpose = Literal["research", "evaluation"]


@dataclass(frozen=True)
class SyntheticBatch:
    """Where a group of synthetic subjects and documents came from.

    A generated batch also records what made it: the generator and its version, the seed and the
    parameters, and the hash of the answer key the set came with (ADR-0023). A hand-authored batch
    has none of those.
    """

    id: UUID
    label: str
    source: BatchSource
    purpose: BatchPurpose
    created_at: datetime
    generator: str | None = None
    generator_version: int | None = None
    seed: int | None = None
    subject_count: int | None = None
    documents_per_subject: int | None = None
    noise_level: int | None = None
    dataset_hash: str | None = None


@dataclass(frozen=True)
class BatchSummary:
    """A batch with how much of it exists, so a load that stopped is visible."""

    batch: SyntheticBatch
    subjects: int
    documents: int

    @property
    def complete(self) -> bool:
        batch = self.batch
        if batch.source != "generated":
            return True
        assert batch.subject_count is not None  # noqa: S101  (the database requires it)
        assert batch.documents_per_subject is not None  # noqa: S101  (the database requires it)
        return (
            self.subjects == batch.subject_count
            and self.documents == batch.subject_count * batch.documents_per_subject
        )


@dataclass(frozen=True)
class LoadResult:
    batch: SyntheticBatch
    loaded: bool  # False when nothing had to be made (the batch already existed in full)
    subjects: int  # made by this call
    documents: int  # made by this call


class CreateSyntheticBatchRequest(BaseModel):
    """What a person asks the generator for. The same request always makes the same batch."""

    seed: int = Field(ge=0, le=2**63 - 1, description="Same seed, same set, byte for byte")
    subjects: int = Field(ge=1, le=API_MAX_SUBJECTS)
    documents_per_subject: int = Field(ge=1, le=API_MAX_DOCUMENTS_PER_SUBJECT)
    noise_level: int = Field(
        ge=0,
        le=3,
        description="0 is clean; 3 has the most abbreviations, negation, and layout noise",
    )
    purpose: BatchPurpose = Field(
        description=(
            "`evaluation` makes subjects kept out of the usual lists; "
            "`research` makes demo subjects"
        )
    )


class SyntheticBatchResponse(BaseModel):
    id: UUID
    label: str
    source: BatchSource
    purpose: BatchPurpose
    created_at: datetime
    generator: str | None
    generator_version: int | None
    seed: int | None
    subject_count: int | None
    documents_per_subject: int | None
    noise_level: int | None
    dataset_hash: str | None
    subjects: int = Field(description="Subjects that exist for this batch")
    documents: int = Field(description="Documents that exist for this batch")
    complete: bool = Field(description="False when a load stopped before every subject was made")


class SyntheticBatchPageResponse(BaseModel):
    items: list[SyntheticBatchResponse]
    next_cursor: str | None


class FixturePartialDate(BaseModel):
    value: str
    precision: Precision


class FixtureSubject(BaseModel):
    key: str
    display_label: str
    recorded_sex: RecordedSex | None = None
    birth_date: FixturePartialDate | None = None


class FixtureDocument(BaseModel):
    file: str
    document_date: FixturePartialDate | None = None  # as a person would record it at upload
    document_type: DocumentType
    source_description: str | None = None
    subject: str | None = None  # the `key` of a fixture subject; None leaves it unassigned


class FixtureManifest(BaseModel):
    """`manifest.json` of a hand-authored fixture set (see backend/fixtures/synthetic/README.md)."""

    label: str
    subjects: list[FixtureSubject]
    documents: list[FixtureDocument]
