"""Types for terminology: coding systems, concepts, and mappings of a fact's wording to them.

A **concept** is a code in a coding system that someone else (or, for the local sample, the project)
defined and a person loaded from a file; it is never made up by a model. A **mapping** says that one
wording of one fact (a condition's text, an observation's name or unit, a medication statement's
substance) means that concept. It adds a meaning beside the fact's own words and never replaces
them (DATA-MODEL 3.12, ADR-0020). Like a fact, a mapping starts `unverified` and is `verified` or
`rejected` only because a person decided so.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from medatlas.fact.type.fact import FactType, MappableField

# What a concept names. A mapping may only point at a concept of the domain its field is about.
ConceptDomain = Literal["condition", "observation", "substance", "unit"]
# `local_sample`: codes invented for MedAtlas, standing for no standard. `external_subset`: some of
# the codes of a standard that someone else maintains.
SystemKind = Literal["local_sample", "external_subset"]
# `exact`: the wording is a concept's display text or code. `rule`: it is a synonym the file lists.
# `ai_suggested`: neither matched, and a model picked a concept from the list it was given
# (then a person decides).
MappingMethod = Literal["exact", "rule", "ai_suggested"]
# A mapping is never "corrected" in M7: choosing another concept is not built (ADR-0020).
MappingState = Literal["unverified", "verified", "rejected"]

# The domain of the concept each field of a fact is matched against.
FIELD_DOMAIN: dict[MappableField, ConceptDomain] = {
    "condition_text": "condition",
    "observation_name": "observation",
    "observation_unit": "unit",
    "medication_substance": "substance",
}
# Which of these a model may be asked about. A unit is a small closed set that rules cover, so a
# model adds risk and nothing else there (ADR-0020).
AI_DOMAINS: tuple[ConceptDomain, ...] = ("condition", "observation", "substance")


# --- what the service works with ----------------------------------------------------------------


@dataclass(frozen=True)
class SystemRef:
    code: str
    version: str
    name: str
    kind: SystemKind


@dataclass(frozen=True)
class SystemView:
    id: UUID
    code: str
    version: str
    name: str
    kind: SystemKind
    license_note: str
    loaded_at: datetime
    concept_count: int


@dataclass(frozen=True)
class ConceptView:
    id: UUID
    system: SystemRef
    code: str
    display: str
    domain: ConceptDomain


@dataclass(frozen=True)
class ConceptEntry:
    """A concept with the synonyms the file lists for it (its display text is `concept.display`)."""

    concept: ConceptView
    synonyms: tuple[str, ...]


@dataclass(frozen=True)
class ConceptPage:
    items: list[ConceptEntry]
    next_cursor: str | None


@dataclass(frozen=True)
class CatalogEntry:
    """One concept a model may choose from, as it is shown to it."""

    concept_id: UUID
    system_code: str
    system_version: str
    code: str
    display: str


@dataclass(frozen=True)
class Match:
    """What deterministic matching found for a wording.

    `concept_id` is set when exactly one concept matched. `ambiguous` is set when more than one did
    (then nothing is mapped: the wording is not guessed). Neither is set when nothing matched.
    """

    concept_id: UUID | None
    method: Literal["exact", "rule"] | None
    ambiguous: bool = False


@dataclass(frozen=True)
class MappingToRecord:
    """A validated candidate, ready to be stored as an `unverified` mapping."""

    fact_id: UUID
    revision_number: int
    field: MappableField
    concept_id: UUID
    method: MappingMethod


@dataclass(frozen=True)
class RecordedMappings:
    """What storing a run's mappings did: new rows, and candidates that already had a mapping."""

    created: int
    already_mapped: int


@dataclass(frozen=True)
class MappingRun:
    """The run that proposed a mapping, which answers "by what method, and when"."""

    run_id: UUID
    component_name: str
    component_version: str
    provider: str | None
    model: str | None
    finished_at: datetime | None


@dataclass(frozen=True)
class NormalizedQuantity:
    """A stated number expressed in the canonical unit of its dimension. Computed, never stored.

    `source_value` and `source_unit` are what the number was multiplied under: the fact's stated
    number and the code of the unit concept its unit wording was mapped to. They are carried with
    the result so it can always be read as "this number, in this unit, is that number in that
    unit". The fact's own words (the stated number and the unit as written) are not replaced.
    """

    value: str
    unit: str
    source_value: str
    source_unit: str


@dataclass(frozen=True)
class Mapping:
    """A mapping as it is read: the fact's own wording beside the concept it was matched to."""

    id: UUID
    fact_id: UUID
    fact_type: FactType
    revision_number: int
    field: MappableField
    source_text: str
    concept: ConceptView
    method: MappingMethod
    verification_state: MappingState
    # The number of the latest decision, or None if nobody has decided. Carried by the review item
    # only (as for a fact, ADR-0018 D1): a mapping's own JSON does not have it.
    decision_number: int | None
    created_at: datetime
    run: MappingRun
    quantity: NormalizedQuantity | None
    # The fact's newest revision now. A mapping whose `revision_number` is lower was made for words
    # the fact has since been corrected away from (ADR-0020 D2): kept, and read as an earlier one.
    current_revision_number: int


@dataclass(frozen=True)
class MappingPage:
    items: list[Mapping]
    next_cursor: str | None


@dataclass(frozen=True)
class MappingReviewContext:
    """Where a mapping's fact was found: its document, and the prompt if a model suggested it."""

    document_id: UUID
    version_id: UUID
    file_name: str
    document_type: str
    subject_label: str
    prompt_name: str | None
    prompt_version: int | None


@dataclass(frozen=True)
class MappingReviewEntry:
    mapping: Mapping
    context: MappingReviewContext


@dataclass(frozen=True)
class MappingReviewPage:
    items: list[MappingReviewEntry]
    next_cursor: str | None


@dataclass(frozen=True)
class MappingDecisionContext:
    """A mapping as it is while it is being decided (its row is locked)."""

    mapping_id: UUID
    state: MappingState
    last_decision_number: int | None


# --- the file a coding system is loaded from ----------------------------------------------------


class ConceptFileEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(pattern=r"^[!-~]{1,100}$")
    display: str = Field(min_length=1, max_length=200)
    domain: ConceptDomain
    synonyms: list[str] = Field(default_factory=list, max_length=50)


class SystemFileHeader(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,49}$")
    version: str = Field(pattern=r"^[0-9A-Za-z._-]{1,32}$")
    name: str = Field(min_length=1, max_length=200)
    kind: SystemKind
    license_note: str = Field(min_length=1, max_length=1000)


class TerminologyFile(BaseModel):
    """A coding system as a file: who it is, how it may be used, and its concepts.

    The format is described in docs/TERMINOLOGY.md.
    """

    model_config = ConfigDict(extra="forbid")

    system: SystemFileHeader
    concepts: list[ConceptFileEntry] = Field(min_length=1, max_length=20000)


class TerminologyFileError(Exception):
    """A terminology file is missing, malformed, or contradicts itself."""


class TerminologyChangedError(Exception):
    """A system version is already loaded with different content (a change is a new version)."""


@dataclass(frozen=True)
class LoadResult:
    system: SystemView
    created: bool


# --- the API's shapes ---------------------------------------------------------------------------


class SystemRefResponse(BaseModel):
    code: str
    version: str
    name: str
    kind: SystemKind


class TerminologySystemResponse(BaseModel):
    id: UUID
    code: str
    version: str
    name: str
    kind: SystemKind
    license_note: str
    loaded_at: datetime
    concept_count: int


class ConceptResponse(BaseModel):
    id: UUID
    system: SystemRefResponse
    code: str
    display: str
    domain: ConceptDomain


class ConceptEntryResponse(BaseModel):
    concept: ConceptResponse
    synonyms: list[str]


class ConceptPageResponse(BaseModel):
    items: list[ConceptEntryResponse]
    next_cursor: str | None


class MappingRunResponse(BaseModel):
    run_id: UUID
    component_name: str
    component_version: str
    provider: str | None
    model: str | None
    finished_at: datetime | None


class NormalizedQuantityResponse(BaseModel):
    """A stated number in the canonical unit of its dimension: computed on reading, never stored.

    It exists only for a unit mapping whose unit has a conversion in the documented table, and it
    is exactly as reliable as that mapping (an unverified mapping gives an unverified conversion).
    A mapping a reviewer rejected has none. `source_value` and `source_unit` are what `value` and
    `unit` were computed from: the stated number and the code of the unit it was mapped to.
    """

    value: str
    unit: str
    source_value: str = Field(description="The number the document states, as a plain decimal.")
    source_unit: str = Field(
        description="The code of the unit concept the stated unit was mapped to (UCUM)."
    )


class MappingResponse(BaseModel):
    """A fact's wording beside the concept it was matched to. Not a fact, and not a diagnosis."""

    id: UUID
    fact_id: UUID
    fact_type: FactType
    revision_number: int
    field: MappableField
    source_text: str = Field(
        description=(
            "The fact's own wording of that revision, exactly as stored. It is never replaced."
        )
    )
    concept: ConceptResponse
    method: MappingMethod
    verification_state: MappingState
    created_at: datetime
    run: MappingRunResponse
    quantity: NormalizedQuantityResponse | None
    current_revision_number: int = Field(
        description=(
            "The fact's newest revision. When it is higher than `revision_number`, this mapping "
            "was made for earlier words of the fact: it is kept, labelled, and not remade."
        )
    )


class MappingPageResponse(BaseModel):
    items: list[MappingResponse]
    next_cursor: str | None
