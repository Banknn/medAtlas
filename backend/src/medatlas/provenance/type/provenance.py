"""Types for a fact's provenance: where it came from, how it was found, and what was decided.

The chain is fact, revisions, decisions, evidence, span, segment, document version, parse run, and
the extraction run with the model calls it made (ADR-0022, AI-ARCHITECTURE 13). It is assembled from
what the other modules store; nothing here is stored or invented. Two things are deliberately not
claimed: that a particular call *produced* a fact (that is not recorded; what is recorded is which
calls were given the segment a quote is in), and anything about the text of a call (no raw model
input or output, no prompt text, no hash: those stay internal until M19).
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from medatlas.ai.type.invocation import InvocationOutcome, PayloadState
from medatlas.document.type.document import DocumentType
from medatlas.fact.type.fact import FactResponse, ReviewEntry
from medatlas.processing.type.run import RunErrorCode, RunStage, RunStatus
from medatlas.verification.type.verification import FactHistory, FactHistoryResponse


@dataclass(frozen=True)
class ProvenanceDocument:
    """The immutable bytes the fact was found in, identified by version and content hash."""

    document_id: UUID
    version_id: UUID
    version_number: int
    file_name: str
    document_type: str
    content_hash: str
    ingested_at: datetime


@dataclass(frozen=True)
class ProvenanceParse:
    """The parse whose segments the extraction read."""

    run_id: UUID
    component_name: str
    component_version: str
    status: RunStatus
    finished_at: datetime | None


@dataclass(frozen=True)
class ProvenanceCall:
    """One recorded model call that was given a segment the fact cites. A record, not a payload."""

    id: UUID
    attempt: int
    retry_of_invocation_id: UUID | None
    outcome: InvocationOutcome
    reason_codes: tuple[str, ...]
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int
    payload_state: PayloadState
    created_at: datetime


@dataclass(frozen=True)
class ProvenanceRun:
    """An extraction run that found evidence for the fact, with its parse and the calls it made.

    `calls` are the run's recorded calls that were given a segment this run cited for the fact;
    `calls_total` is how many calls the run made in all. `evidence_ids` are the fact's evidence
    links this run found.
    """

    run_id: UUID
    stage: RunStage
    is_producer: bool
    component_name: str
    component_version: str
    status: RunStatus
    error_code: RunErrorCode | None
    queued_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    provider: str | None
    model: str | None
    prompt_name: str | None
    prompt_version: int | None
    proposals_accepted: int | None
    proposals_corroborated: int | None
    proposals_rejected: int | None
    evidence_ids: tuple[UUID, ...]
    parse: ProvenanceParse | None
    calls_total: int
    calls: tuple[ProvenanceCall, ...]


@dataclass(frozen=True)
class FactProvenance:
    """Everything the explorer shows about one fact."""

    entry: ReviewEntry  # the fact as it is now, with its document and its producing run's prompt
    document: ProvenanceDocument
    history: FactHistory
    runs: tuple[ProvenanceRun, ...]  # the producing run first, then the others in time order


# --- the API's shapes ---------------------------------------------------------------------------


class ProvenanceDocumentResponse(BaseModel):
    document_id: UUID
    version_id: UUID
    version_number: int
    file_name: str
    document_type: DocumentType
    content_hash: str
    ingested_at: datetime


class ProvenanceParseResponse(BaseModel):
    run_id: UUID
    component_name: str
    component_version: str
    status: RunStatus
    finished_at: datetime | None


class ProvenanceCallResponse(BaseModel):
    """A recorded model call: what happened, not what was said. No input, output, or hash."""

    id: UUID
    attempt: int
    retry_of_invocation_id: UUID | None
    outcome: InvocationOutcome
    reason_codes: list[str]
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int
    payload_state: PayloadState
    created_at: datetime


class ProvenancePromptResponse(BaseModel):
    """The prompt a run gave the model: its name and version, never its text."""

    name: str
    version: int


class ProvenanceRunResponse(BaseModel):
    run_id: UUID
    stage: RunStage
    is_producer: bool
    component_name: str
    component_version: str
    status: RunStatus
    error_code: RunErrorCode | None
    queued_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    provider: str | None
    model: str | None
    prompt: ProvenancePromptResponse | None
    proposals_accepted: int | None
    proposals_corroborated: int | None
    proposals_rejected: int | None
    evidence_ids: list[UUID]
    parse: ProvenanceParseResponse | None
    calls_total: int
    calls: list[ProvenanceCallResponse]


class FactProvenanceResponse(BaseModel):
    """A fact's whole history: the fact, its document, its decisions and revisions, and its runs.

    The fact is exactly what the fact endpoints return (its evidence carries the quotes, the
    sections, and the offsets, and the run that found each). `runs` lists every extraction run
    that found evidence for it, the one that created it first. Each run lists the recorded calls
    that were given a segment the fact cites: that says which calls could have produced the fact,
    not which one did. Document content is in this response, so it is never cached.
    """

    fact: FactResponse
    document: ProvenanceDocumentResponse
    history: FactHistoryResponse
    runs: list[ProvenanceRunResponse]
