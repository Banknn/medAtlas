"""Types for facts: what the database stores, what a reader is shown, and what the API returns.

A fact is a statement a source makes about a subject (DATA-MODEL 3.6), never a claim that it is
true. Three independent things describe it and must always be shown together: its **origin** (who
or what produced it), its **verification state** (what a person has done with it), and its
**certainty** (how sure the source is). The API cannot return a fact without them (ARCHITECTURE
section 4).
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

FactType = Literal["condition", "observation", "medication_statement"]
Origin = Literal["ai_extracted"]
VerificationState = Literal["unverified"]
Certainty = Literal["stated", "hedged", "unknown"]
Polarity = Literal["affirmed", "negated"]
Experiencer = Literal["subject", "family_member", "other"]
Modality = Literal["actual", "planned", "hypothetical", "historical"]
EvidenceRole = Literal["supports", "context"]
MedicationStatus = Literal["taking", "stopped", "planned"]
# How a time was obtained (ADR-0017). `not_stated`: the document gives none. `unresolved`: it states
# one that code cannot place. A fact never assessed for time (every condition) has no temporal row.
TemporalBasis = Literal["stated_date", "relative_to_document_date", "unresolved", "not_stated"]
# The same three values as a subject's recorded dates; `fact` may not import `subject`.
DatePrecision = Literal["year", "month", "day"]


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
class TemporalToRecord:
    """The validated time of an observation or a medication statement, as the resolver returned it.

    `phrase` is the date words as the document has them and `phrase_span` is where they are (found
    by deterministic code); both are None exactly when `basis` is `not_stated`. `anchor_start` and
    `anchor_precision` are the recorded document date a relative phrase was resolved against.
    """

    basis: TemporalBasis
    certainty: Certainty
    phrase: str | None
    phrase_span: LocatedSpan | None
    start: date | None
    end: date | None
    precision: DatePrecision | None
    anchor_start: date | None
    anchor_precision: DatePrecision | None
    resolver_version: str


@dataclass(frozen=True)
class ObservationToRecord:
    """A validated observation proposal. Every text is the document's own wording."""

    name: str
    value_text: str
    value_numeric: Decimal | None  # exactly the parse of `value_text` when it is a plain decimal
    unit: str | None
    reference_range: str | None
    flag: str | None
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    certainty: Certainty
    span: LocatedSpan
    temporal: TemporalToRecord


@dataclass(frozen=True)
class MedicationToRecord:
    """A validated medication statement: what a document says, never an order.

    Nothing here is computed. `status` and `status_text` are both set or both None: a status is
    stored only with the words that state it.
    """

    substance: str
    dose: str | None
    route: str | None
    frequency: str | None
    status: MedicationStatus | None
    status_text: str | None
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    certainty: Certainty
    span: LocatedSpan
    temporal: TemporalToRecord


FactToRecord = ConditionToRecord | ObservationToRecord | MedicationToRecord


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
class ConditionContent:
    condition_text: str


@dataclass(frozen=True)
class ObservationContent:
    name: str
    value_text: str
    value_numeric: Decimal | None
    unit: str | None
    reference_range: str | None
    flag: str | None


@dataclass(frozen=True)
class MedicationContent:
    substance: str
    dose: str | None
    route: str | None
    frequency: str | None
    status: MedicationStatus | None
    status_text: str | None


@dataclass(frozen=True)
class Temporal:
    """The time of one revision of an observation or a medication statement, as stored."""

    basis: TemporalBasis
    certainty: Certainty
    phrase: str | None
    phrase_evidence_id: UUID | None
    start: date | None
    end: date | None
    precision: DatePrecision | None
    anchor_start: date | None
    anchor_precision: DatePrecision | None
    resolver_version: str


@dataclass(frozen=True)
class Fact:
    """A fact at its current revision. `content` is the typed detail of `fact_type`; `temporal` is
    present for an observation and a medication statement and absent for a condition."""

    id: UUID
    subject_id: UUID
    fact_type: FactType
    origin: Origin
    verification_state: VerificationState
    certainty: Certainty
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    content: ConditionContent | ObservationContent | MedicationContent
    temporal: Temporal | None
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


class TemporalDateResponse(BaseModel):
    """A clinical date with its precision: `{"value": "2024-03", "precision": "month"}`."""

    value: str
    precision: DatePrecision


class TemporalResponse(BaseModel):
    """When an observation or a medication statement is said to be true or to have happened.

    `basis` says how it was obtained, and `not_stated` and `unresolved` are different: the document
    gave no time, or gave one that could not be placed (then `phrase` shows the words). Dates are
    `null` unless the basis places the time. A relative phrase is resolved only against the recorded
    document date, which is returned as `anchor`; nothing is ever resolved against the upload time
    or the current date.
    """

    basis: TemporalBasis
    certainty: Certainty
    phrase: str | None
    phrase_evidence_id: UUID | None
    start: TemporalDateResponse | None
    end: TemporalDateResponse | None
    precision: DatePrecision | None
    anchor: TemporalDateResponse | None
    resolver_version: str


class FactResponseBase(BaseModel):
    """What every fact shows: its three dimensions (origin, state, certainty) and its provenance."""

    id: UUID
    subject_id: UUID
    origin: Origin
    verification_state: VerificationState
    certainty: Certainty
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    revision_number: int
    created_at: datetime
    producer: FactProducerResponse
    evidence: list[FactEvidenceResponse]


class ConditionFactResponse(FactResponseBase):
    """A condition. Its shape is exactly what it was before observations existed."""

    fact_type: Literal["condition"]
    condition_text: str


class ObservationFactResponse(FactResponseBase):
    """An observation: a measurement or finding as the document states it. Nothing is converted."""

    fact_type: Literal["observation"]
    name: str
    value_text: str
    value_numeric: str | None  # the exact decimal as text, only when `value_text` is a plain number
    unit: str | None
    reference_range: str | None
    flag: str | None
    temporal: TemporalResponse


class MedicationStatementFactResponse(FactResponseBase):
    """A statement in a document about a medicine: information, never an order or advice."""

    fact_type: Literal["medication_statement"]
    substance: str
    dose: str | None
    route: str | None
    frequency: str | None
    status: MedicationStatus | None
    status_text: str | None
    temporal: TemporalResponse


FactResponse = Annotated[
    ConditionFactResponse | ObservationFactResponse | MedicationStatementFactResponse,
    Field(discriminator="fact_type"),
]


class FactPageResponse(BaseModel):
    items: list[FactResponse]
    next_cursor: str | None
