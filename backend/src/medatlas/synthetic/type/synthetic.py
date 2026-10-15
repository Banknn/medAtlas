"""Types for the synthetic module: batches of synthetic data and the fixture-set manifest."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from medatlas.document.type.document import DocumentType
from medatlas.subject.type.partial_date import Precision
from medatlas.subject.type.subject import RecordedSex

BatchSource = Literal["hand_authored"]


@dataclass(frozen=True)
class SyntheticBatch:
    """Where a group of synthetic subjects and documents came from."""

    id: UUID
    label: str
    source: BatchSource
    created_at: datetime


@dataclass(frozen=True)
class LoadResult:
    batch: SyntheticBatch
    loaded: bool  # False when the batch had already been loaded
    subjects: int
    documents: int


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
