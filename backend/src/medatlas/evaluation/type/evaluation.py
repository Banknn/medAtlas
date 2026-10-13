"""Types for the evaluation module: datasets, cases, runs, results, and the dataset file format.

An evaluation measures how a prompt and a provider behave on a fixed set of cases
(docs/EVALUATION.md).
Results hold identifiers, outcomes, and counts, never model or document text.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from medatlas.ai.type.invocation import InvocationOutcome


@dataclass(frozen=True)
class EvalDataset:
    id: UUID
    name: str
    version: int
    description: str
    content_hash: str
    is_synthetic: bool
    created_at: datetime


@dataclass(frozen=True)
class EvalCase:
    id: UUID
    dataset_id: UUID
    case_key: str
    input_text: str


@dataclass(frozen=True)
class EvalRun:
    id: UUID
    dataset_id: UUID
    prompt_version_id: UUID
    provider: str
    started_at: datetime
    finished_at: datetime | None


@dataclass(frozen=True)
class CaseOutcome:
    """How one case ended: the outcome of its final model call, and how many calls it took."""

    case_key: str
    outcome: InvocationOutcome
    attempts: int
    ai_invocation_id: UUID


@dataclass(frozen=True)
class EvalSummary:
    """The scores of one run.

    `parse_rate` is the share of cases whose final answer was valid JSON; `schema_valid_rate` the
    share whose final answer also matched the schema. Both are None for a run with no results.
    """

    run: EvalRun
    total: int
    outcome_counts: Mapping[str, int]
    retried: int
    parse_rate: float | None
    schema_valid_rate: float | None
    cases: tuple[CaseOutcome, ...]


class DatasetChangedError(Exception):
    """A dataset with this name and version is already stored with different content."""

    def __init__(self, name: str, version: int) -> None:
        super().__init__(f"dataset {name} v{version} was changed without a new version")
        self.name = name
        self.version = version


class DatasetFileError(Exception):
    """The dataset file is missing or malformed."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class CaseFixture(_Strict):
    key: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")
    input: str = Field(min_length=1, max_length=10_000)


class DatasetFixture(_Strict):
    """A dataset file. It must declare itself synthetic (AGENTS.md section 7)."""

    synthetic: Literal[True]
    name: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    version: int = Field(ge=1)
    description: str = Field(min_length=1, max_length=500)
    cases: list[CaseFixture] = Field(min_length=1)
