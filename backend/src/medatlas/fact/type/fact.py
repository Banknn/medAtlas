"""Types for facts: what the database stores, what a reader is shown, and what the API returns.

A fact is a statement a source makes about a subject (DATA-MODEL 3.6), never a claim that it is
true. Three independent things describe it and must always be shown together: its **origin** (who
or what produced it), its **verification state** (what a person has done with it), and its
**certainty** (how sure the source is). The API cannot return a fact without them (ARCHITECTURE
section 4).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

FactType = Literal["condition"]
Origin = Literal["ai_extracted"]
VerificationState = Literal["unverified"]
Certainty = Literal["stated", "hedged", "unknown"]
Polarity = Literal["affirmed", "negated"]
Experiencer = Literal["subject", "family_member", "other"]
Modality = Literal["actual", "planned", "hypothetical", "historical"]
EvidenceRole = Literal["supports"]


@dataclass(frozen=True)
class LocatedSpan:
    """An exact range of one segment's text, found by deterministic code (never by the model)."""

    segment_id: UUID
    start_offset: int
    end_offset: int
    quote: str


@dataclass(frozen=True)
class ConditionToRecord:
    """A validated condition proposal, ready to be stored as a fact or recorded as corroboration."""

    condition_text: str
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    certainty: Certainty
    span: LocatedSpan


@dataclass(frozen=True)
class RecordResult:
    """What recording a run's proposals did: new facts, and proposals that matched existing ones."""

    created: int
    corroborated: int


# --- what a reader is shown ---------------------------------------------------------------------


@dataclass(frozen=True)
class FactEvidence:
    """One piece of evidence: a quote in a segment, found by a run. `segment_text` is context."""

    id: UUID
    role: EvidenceRole
    processing_run_id: UUID
    span_id: UUID
    segment_id: UUID
    segment_path: str
    parse_run_id: UUID
    start_offset: int
    end_offset: int
    quote: str
    segment_text: str


@dataclass(frozen=True)
class FactProducer:
    """The run that produced a fact, which answers "how, by what, and when" (AI-ARCHITECTURE 13)."""

    run_id: UUID
    component_name: str
    component_version: str
    provider: str | None
    model: str | None
    finished_at: datetime | None


@dataclass(frozen=True)
class Fact:
    id: UUID
    subject_id: UUID
    fact_type: FactType
    origin: Origin
    verification_state: VerificationState
    certainty: Certainty
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    condition_text: str
    revision_number: int
    created_at: datetime
    producer: FactProducer
    evidence: tuple[FactEvidence, ...]


@dataclass(frozen=True)
class FactPage:
    items: list[Fact]
    next_cursor: str | None


# --- the API's shapes ---------------------------------------------------------------------------


class FactEvidenceResponse(BaseModel):
    """What supports a fact. The quote is document content, as sensitive as the document."""

    id: UUID
    role: EvidenceRole
    processing_run_id: UUID
    segment_id: UUID
    segment_path: str
    parse_run_id: UUID
    start_offset: int
    end_offset: int
    quote: str
    segment_text: str


class FactProducerResponse(BaseModel):
    run_id: UUID
    component_name: str
    component_version: str
    provider: str | None
    model: str | None
    finished_at: datetime | None


class FactResponse(BaseModel):
    """A fact with all three dimensions always present: origin, state, and certainty."""

    id: UUID
    subject_id: UUID
    fact_type: FactType
    origin: Origin
    verification_state: VerificationState
    certainty: Certainty
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    condition_text: str
    revision_number: int
    created_at: datetime
    producer: FactProducerResponse
    evidence: list[FactEvidenceResponse]


class FactPageResponse(BaseModel):
    items: list[FactResponse]
    next_cursor: str | None
