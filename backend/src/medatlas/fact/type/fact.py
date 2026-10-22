"""Types for facts: what the database stores, what a reader is shown, and what the API returns.

A fact is a statement a source makes about a subject (DATA-MODEL 3.6), never a claim that it is
true. Three independent things describe it and must always be shown together: its **origin** (who
or what produced it), its **verification state** (what a person has done with it), and its
**certainty** (how sure the source is). The API cannot return a fact without them (ARCHITECTURE
section 4).
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

FactType = Literal["condition", "observation", "medication_statement", "procedure", "event"]
Origin = Literal["ai_extracted"]
# What a person has done with a fact (ADR-0002, ADR-0018). Only a decision moves it off
# `unverified`.
VerificationState = Literal["unverified", "verified", "corrected", "rejected"]
Certainty = Literal["stated", "hedged", "unknown"]
Polarity = Literal["affirmed", "negated"]
Experiencer = Literal["subject", "family_member", "other"]
Modality = Literal["actual", "planned", "hypothetical", "historical"]
EvidenceRole = Literal["supports", "context"]
MedicationStatus = Literal["taking", "stopped", "planned"]
# The wordings of a fact's content that can be matched to a standard concept (ADR-0020): a
# condition's text, an observation's name and its unit, and a medication statement's substance.
MappableField = Literal[
    "condition_text", "observation_name", "observation_unit", "medication_substance"
]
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
    """The validated time of every kind but a condition, as the resolver returned it.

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


@dataclass(frozen=True)
class ProcedureToRecord:
    """A validated procedure proposal: what the document says was done or is planned.

    Whether it was done or is planned is `modality`; nothing here is a plan, an order, or advice.
    """

    procedure_text: str
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    certainty: Certainty
    span: LocatedSpan
    temporal: TemporalToRecord


@dataclass(frozen=True)
class EventToRecord:
    """A validated event proposal: an admission, a discharge, a visit, as the document words it."""

    event_text: str
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    certainty: Certainty
    span: LocatedSpan
    temporal: TemporalToRecord


FactToRecord = (
    ConditionToRecord | ObservationToRecord | MedicationToRecord | ProcedureToRecord | EventToRecord
)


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
class ProcedureContent:
    procedure_text: str


@dataclass(frozen=True)
class EventContent:
    event_text: str


@dataclass(frozen=True)
class Temporal:
    """The time of one revision of every kind but a condition, as stored."""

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
    present for every kind but a condition (a condition is never read for a time)."""

    id: UUID
    subject_id: UUID
    fact_type: FactType
    origin: Origin
    verification_state: VerificationState
    certainty: Certainty
    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    content: (
        ConditionContent | ObservationContent | MedicationContent | ProcedureContent | EventContent
    )
    temporal: Temporal | None
    revision_number: int
    # The latest decision made about it, or None if nobody has decided. Read by the review item and
    # the verification service; no fact response carries it (ADR-0018, D1).
    decision_number: int | None
    created_at: datetime
    producer: FactProducer
    evidence: tuple[FactEvidence, ...]


@dataclass(frozen=True)
class FactPage:
    items: list[Fact]
    next_cursor: str | None


@dataclass(frozen=True)
class MappableText:
    """One wording of a fact's current revision that a normalization may match to a concept.

    `text` is the fact's own wording, exactly as stored (an observation with no unit has no unit
    wording to map). Nothing about it is changed by being matched.
    """

    fact_id: UUID
    revision_number: int
    field: MappableField
    text: str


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
    """When an observation, medication statement, procedure, or event is said to be true or to have
    happened.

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


class ProcedureFactResponse(FactResponseBase):
    """A procedure the document says was done or is planned, as it words it. Not an order."""

    fact_type: Literal["procedure"]
    procedure_text: str
    temporal: TemporalResponse


class EventFactResponse(FactResponseBase):
    """An event the document states (an admission, a discharge, a visit, ...), as it words it."""

    fact_type: Literal["event"]
    event_text: str
    temporal: TemporalResponse


FactResponse = Annotated[
    ConditionFactResponse
    | ObservationFactResponse
    | MedicationStatementFactResponse
    | ProcedureFactResponse
    | EventFactResponse,
    Field(discriminator="fact_type"),
]


class FactPageResponse(BaseModel):
    items: list[FactResponse]
    next_cursor: str | None


# --- the content of one revision (ADR-0018) ------------------------------------------------------
#
# A revision is what a fact says at one point: the assertion attributes and the typed content of
# its kind. Revision 1 is the extraction's, exactly as validated; a later one is a reviewer's
# correction. The same models describe a correction a reviewer sends and a revision the history
# shows. Texts are limited as the database limits them, trimmed, and may hold no control character
# (a NUL cannot be stored); an optional text that is blank is no text.

_CONTROL_CHARACTER = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def _no_control_characters(value: str) -> str:
    if _CONTROL_CHARACTER.search(value):
        raise ValueError("a control character is not allowed")
    return value


def _blank_is_none(value: Any) -> Any:
    return None if isinstance(value, str) and not value.strip() else value


Text50 = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=50),
    AfterValidator(_no_control_characters),
]
Text100 = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
    AfterValidator(_no_control_characters),
]
Text200 = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    AfterValidator(_no_control_characters),
]
Text500 = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=500),
    AfterValidator(_no_control_characters),
]
OptionalText50 = Annotated[Text50 | None, BeforeValidator(_blank_is_none)]
OptionalText100 = Annotated[Text100 | None, BeforeValidator(_blank_is_none)]


class _RevisionAttributes(BaseModel):
    """What the document says about a fact, whatever its kind (the four shared attributes)."""

    model_config = ConfigDict(extra="forbid")

    polarity: Polarity
    experiencer: Experiencer
    modality: Modality
    certainty: Certainty


class ConditionRevisionContent(_RevisionAttributes):
    fact_type: Literal["condition"]
    condition_text: Text500


class ObservationRevisionContent(_RevisionAttributes):
    """An observation as the document states it. `value_numeric` is not sent: code derives it."""

    fact_type: Literal["observation"]
    name: Text200
    value_text: Text100
    unit: OptionalText50 = None
    reference_range: OptionalText100 = None
    flag: OptionalText50 = None


class MedicationRevisionContent(_RevisionAttributes):
    """A medication statement as the document makes it; a status comes with its words."""

    fact_type: Literal["medication_statement"]
    substance: Text200
    dose: OptionalText100 = None
    route: OptionalText50 = None
    frequency: OptionalText100 = None
    status: MedicationStatus | None = None
    status_text: OptionalText100 = None

    @model_validator(mode="after")
    def _status_comes_with_its_words(self) -> "MedicationRevisionContent":
        if (self.status is None) != (self.status_text is None):
            raise ValueError(
                "a status is given together with the words that state it, or not at all"
            )
        return self


class ProcedureRevisionContent(_RevisionAttributes):
    fact_type: Literal["procedure"]
    procedure_text: Text500


class EventRevisionContent(_RevisionAttributes):
    fact_type: Literal["event"]
    event_text: Text500


RevisionContent = Annotated[
    ConditionRevisionContent
    | ObservationRevisionContent
    | MedicationRevisionContent
    | ProcedureRevisionContent
    | EventRevisionContent,
    Field(discriminator="fact_type"),
]


@dataclass(frozen=True)
class RevisionView:
    """One revision of a fact as stored: who wrote it (a run or a reviewer) and its content."""

    revision_number: int
    created_at: datetime
    created_by_run_id: UUID | None
    created_by_user_id: UUID | None
    content: (
        ConditionRevisionContent
        | ObservationRevisionContent
        | MedicationRevisionContent
        | ProcedureRevisionContent
        | EventRevisionContent
    )


class RevisionResponse(BaseModel):
    revision_number: int
    created_at: datetime
    written_by: Literal["extraction", "reviewer"]
    run_id: UUID | None
    reviewer_id: UUID | None
    content: RevisionContent


# --- what a decision needs to know about a fact, and the review queue ----------------------------


@dataclass(frozen=True)
class DecisionContext:
    """A fact as it is while it is being decided (its row is locked)."""

    fact_id: UUID
    fact_type: FactType
    state: VerificationState
    revision_number: int
    last_decision_number: int | None


# Why a fact is worth a closer look, as codes. Each is a fact about the stored record, so the order
# of the queue can always be explained: the document itself is unsure (`certainty_hedged`,
# `certainty_unknown`), or its time could not be placed (`time_unresolved`) or is doubtful
# (`time_uncertain`). The model's confidence is never used (ADR-0003).
ReviewReason = Literal["certainty_hedged", "certainty_unknown", "time_unresolved", "time_uncertain"]


@dataclass(frozen=True)
class ReviewContext:
    """Where a fact was found and what asked for it: its document and the prompt the model got.

    The prompt is the producing run's (name and version only: never its text or hash). Every run
    that produces a fact is an `extract` run, and the database requires such a run to name its
    prompt version (migration 0010), so these are always present and never inferred.
    """

    document_id: UUID
    version_id: UUID
    file_name: str
    document_type: str
    subject_label: str
    prompt_name: str
    prompt_version: int


@dataclass(frozen=True)
class ReviewEntry:
    fact: Fact
    context: ReviewContext
    reasons: tuple[ReviewReason, ...]


@dataclass(frozen=True)
class ReviewPage:
    items: list[ReviewEntry]
    next_cursor: str | None


@dataclass(frozen=True)
class ChronologicalPage:
    """A subject's facts in time order, each with its document, and how many matched in all.

    `total` counts every fact that matched the filters; `items` holds at most the asked limit of
    them, so `total > len(items)` means the answer was cut and the reader must be told.
    """

    items: list[ReviewEntry]
    total: int
