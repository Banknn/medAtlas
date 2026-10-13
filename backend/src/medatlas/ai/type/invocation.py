"""Types for recording model calls: the outcome, the stored record, and the result a caller gets.

An invocation record holds identifiers, hashes, counts, and codes. It never holds model or document
text: that lives only in the payload (docs/DATA-MODEL.md section 3.15).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

# How one call ended. `domain_invalid`: the reply was valid in form, but at least one proposal in it
# failed the calling module's own checks (the module reports which; the others are still used).
InvocationOutcome = Literal[
    "ok",
    "unparseable",
    "schema_invalid",
    "domain_invalid",
    "refused",
    "output_too_large",
    "provider_error",
]
# Which kind of check rejected a proposal. A closed set; a code says why, never what it said.
RejectionLayer = Literal["evidence", "domain"]
# `none`: there was nothing to keep. `retained`: the payload holds text. `purged`: it was cleared.
PayloadState = Literal["retained", "purged", "none"]


@dataclass(frozen=True)
class ProposalRejection:
    """One proposal in a valid reply that the calling module rejected.

    `proposal_index` is its position in the reply. The reason is a code: the proposal's own text
    stays in the payload and is never copied here.
    """

    proposal_index: int
    layer: RejectionLayer
    reason_code: str


@dataclass(frozen=True)
class Invocation:
    """One call to a provider (one attempt)."""

    id: UUID
    prompt_version_id: UUID
    processing_run_id: UUID | None
    provider: str
    model: str
    temperature: float | None
    max_output_tokens: int | None
    attempt: int
    retry_of_invocation_id: UUID | None
    input_ids: tuple[UUID, ...]
    input_hash: str
    output_hash: str | None
    output_chars: int | None
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int
    outcome: InvocationOutcome
    reason_codes: tuple[str, ...]
    payload_state: PayloadState
    created_at: datetime


@dataclass(frozen=True)
class NewInvocation:
    """What the recorder stores about one call, before the database adds its id and time.

    The payload state is not here: the recorder decides it from whether there is any text to keep.
    """

    prompt_version_id: UUID
    processing_run_id: UUID | None
    provider: str
    model: str
    temperature: float | None
    max_output_tokens: int | None
    attempt: int
    retry_of_invocation_id: UUID | None
    input_ids: tuple[UUID, ...]
    input_hash: str
    output_hash: str | None
    output_chars: int | None
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int
    outcome: InvocationOutcome
    reason_codes: tuple[str, ...]


@dataclass(frozen=True)
class InvocationPayload:
    """The sensitive text of a call. Internal only: no API response carries it."""

    invocation_id: UUID
    raw_output: str | None
    captured_input: str | None
    purged_at: datetime | None


@dataclass(frozen=True)
class StructuredResult[T: BaseModel]:
    """What a caller gets back from a structured-output call.

    `value` is set when the final attempt was `ok` or `domain_invalid`, and has been validated
    against the output model; for `domain_invalid`, `rejections` says which of its proposals the
    calling module rejected. The raw model output is not returned: it is reachable only through the
    payload.
    """

    outcome: InvocationOutcome
    value: T | None
    invocations: tuple[Invocation, ...]
    rejections: tuple[ProposalRejection, ...] = ()

    @property
    def final(self) -> Invocation:
        return self.invocations[-1]
