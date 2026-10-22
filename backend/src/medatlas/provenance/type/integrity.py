"""Types for the integrity checks: the catalog, what a run of them finds, and what the API returns.

A check asserts one thing about every row it examines (ADR-0022, D2). The catalog below is the
single list of checks: a code, the family it belongs to, what it counts, and what kind of record a
violation names. The SQL for each lives in the repo, keyed by the same code, and a test checks the
two agree.

A report carries codes, counts, and ids. It never carries a quote, a segment, a wording, or any
model content: a violation names a record and (when there is one) its fact, and the reader goes to
the fact to see why.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

CheckGroup = Literal["quote", "references", "completeness", "state"]
# What a check counts. The count of rows examined is a count of these.
CheckUnit = Literal["spans", "segments", "links", "runs", "decisions", "calls", "facts", "contents"]
# What a violation names. A kind of record and its id; `fact` for the checks whose unit is a fact.
RecordKind = Literal[
    "source_span",
    "segment",
    "evidence_link",
    "processing_run",
    "verification_decision",
    "ai_invocation",
    "fact",
]
CheckStatus = Literal["passed", "failed", "not_run"]
# Why a check did not run. A closed set: no message from the database travels in a report.
NotRunReason = Literal["check_failed", "timed_out"]
ReportStatus = Literal["passed", "failed", "not_run"]
# What the checks do not look at (ADR-0022, D3), so a clean report is not read as more than it is.
NotCovered = Literal["concept_mappings", "stored_bytes", "segment_text"]

DEFAULT_LIMIT = 20
MAX_LIMIT = 100
# The statement timeout of the API's run, per query. The command line has none.
API_STATEMENT_TIMEOUT_MS = 30_000


@dataclass(frozen=True)
class CheckDefinition:
    code: str
    group: CheckGroup
    unit: CheckUnit
    record_kind: RecordKind


# The catalog, in the order a report lists it. What each asserts is written in ADR-0022 and in the
# SQL next to it in `integrity_repo`; a test checks that a code starts with its group's name.
CHECKS: tuple[CheckDefinition, ...] = (
    CheckDefinition("quote.span_text", "quote", "spans", "source_span"),
    CheckDefinition("references.evidence_targets", "references", "links", "evidence_link"),
    CheckDefinition("references.span_segment", "references", "spans", "source_span"),
    CheckDefinition("references.segment_source", "references", "segments", "segment"),
    CheckDefinition("references.run_inputs", "references", "runs", "processing_run"),
    CheckDefinition(
        "references.decision_targets", "references", "decisions", "verification_decision"
    ),
    CheckDefinition("references.revision_content", "references", "facts", "fact"),
    CheckDefinition("references.content_revision", "references", "contents", "fact"),
    CheckDefinition("references.invocation_targets", "references", "calls", "ai_invocation"),
    CheckDefinition("references.unused_span", "references", "spans", "source_span"),
    CheckDefinition("completeness.fact_producer", "completeness", "facts", "fact"),
    CheckDefinition("completeness.first_revision", "completeness", "facts", "fact"),
    CheckDefinition("completeness.fact_support", "completeness", "facts", "fact"),
    CheckDefinition("completeness.evidence_scope", "completeness", "links", "evidence_link"),
    CheckDefinition("completeness.evidence_call", "completeness", "links", "evidence_link"),
    CheckDefinition("completeness.time_context", "completeness", "facts", "fact"),
    CheckDefinition("state.latest_decision", "state", "facts", "fact"),
    CheckDefinition("state.decision_chain", "state", "facts", "fact"),
    CheckDefinition("state.revision_numbers", "state", "facts", "fact"),
    CheckDefinition("state.correction_decision", "state", "facts", "fact"),
    CheckDefinition("state.payload", "state", "calls", "ai_invocation"),
)

NOT_COVERED: tuple[NotCovered, ...] = ("concept_mappings", "stored_bytes", "segment_text")


@dataclass(frozen=True)
class Violation:
    """One row that breaks a check: what kind of record, which one, and its fact when it has one."""

    record_kind: RecordKind
    record_id: UUID
    fact_id: UUID | None


@dataclass(frozen=True)
class CheckResult:
    """What one check found. `violations` is always the full count; `listed` is capped."""

    code: str
    group: CheckGroup
    unit: CheckUnit
    status: CheckStatus
    not_run_reason: NotRunReason | None
    examined: int
    violations: int
    listed: tuple[Violation, ...]


@dataclass(frozen=True)
class IntegrityReport:
    """The checks of one run, taken from one snapshot of the database.

    `failed` if any check found a violation; otherwise `not_run` if any check could not run;
    otherwise `passed`. A check that did not run is never counted as a pass.
    """

    status: ReportStatus
    checked_at: datetime
    limit: int
    checks: tuple[CheckResult, ...]
    not_covered: tuple[NotCovered, ...]

    @property
    def exit_code(self) -> int:
        """0: every check ran and none found a violation. 1: a violation. 2: something not run."""
        return {"passed": 0, "failed": 1, "not_run": 2}[self.status]


# --- the API's shapes ---------------------------------------------------------------------------


class IntegrityViolationResponse(BaseModel):
    record_kind: RecordKind
    record_id: UUID
    fact_id: UUID | None


class IntegrityCheckResponse(BaseModel):
    """One check: how many rows it examined, how many broke it, and some of them.

    `violations` is the whole count. `listed` holds at most the requested limit of them, so
    `violations > len(listed)` means the listing was cut. A check that did not run examined
    nothing and says why in `not_run_reason`.
    """

    code: str
    group: CheckGroup
    unit: CheckUnit
    status: CheckStatus
    not_run_reason: NotRunReason | None
    examined: int
    violations: int
    listed: list[IntegrityViolationResponse]


class IntegrityReportResponse(BaseModel):
    """The data-health report. Codes, counts, and ids only: no document text or model content.

    `not_covered` names what these checks do not look at. A `passed` report means the rows
    examined satisfy what each check asserts, and nothing more.
    """

    status: ReportStatus
    checked_at: datetime
    limit: int
    checks: list[IntegrityCheckResponse]
    not_covered: list[NotCovered]
