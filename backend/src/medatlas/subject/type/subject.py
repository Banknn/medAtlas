"""Types for the subject module: the domain model and the API request and response shapes."""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, StringConstraints

from medatlas.subject.type.partial_date import PartialDate, Precision

RecordedSex = Literal["female", "male", "other", "unknown"]


@dataclass(frozen=True)
class Subject:
    """The (always synthetic) person medical information is about.

    Recorded demographics are not facts and carry no clinical weight (DATA-MODEL 3.1).
    """

    id: UUID
    display_label: str
    is_synthetic: bool
    purpose: str
    recorded_sex: RecordedSex | None
    birth_date: PartialDate | None
    synthetic_batch_id: UUID | None
    created_at: datetime


class PartialDateModel(BaseModel):
    """A date with its precision: `{"value": "1984-03", "precision": "month"}`."""

    value: str
    precision: Precision


class CreateSubjectRequest(BaseModel):
    """A subject is always created synthetic: there is no field to say otherwise."""

    display_label: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]
    recorded_sex: RecordedSex | None = None
    birth_date: PartialDateModel | None = None


class SubjectResponse(BaseModel):
    id: UUID
    display_label: str
    is_synthetic: bool
    purpose: Literal["research", "evaluation"]
    recorded_sex: RecordedSex | None
    birth_date: PartialDateModel | None
    synthetic_batch_id: UUID | None
    created_at: datetime


class SubjectPageResponse(BaseModel):
    items: list[SubjectResponse]
    next_cursor: str | None
