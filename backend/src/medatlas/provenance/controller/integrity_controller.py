"""HTTP boundary for the data-health report: read-only, synchronous, and never cached.

It runs every integrity check over the whole database in one read-only snapshot, with a statement
timeout, and refuses with 503 `schema_out_of_date` when a migration is not applied (ADR-0022, D4).
The report holds codes, counts, and ids only.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from medatlas.platform.db import Database
from medatlas.platform.deps import get_database
from medatlas.platform.errors import problem_responses
from medatlas.provenance.service import integrity_service
from medatlas.provenance.type.integrity import (
    API_STATEMENT_TIMEOUT_MS,
    DEFAULT_LIMIT,
    MAX_LIMIT,
    IntegrityCheckResponse,
    IntegrityReport,
    IntegrityReportResponse,
    IntegrityViolationResponse,
)

router = APIRouter(tags=["provenance"], responses=problem_responses(422))


def report_response(report: IntegrityReport) -> IntegrityReportResponse:
    return IntegrityReportResponse(
        status=report.status,
        checked_at=report.checked_at,
        limit=report.limit,
        checks=[
            IntegrityCheckResponse(
                code=check.code,
                group=check.group,
                unit=check.unit,
                status=check.status,
                not_run_reason=check.not_run_reason,
                examined=check.examined,
                violations=check.violations,
                listed=[
                    IntegrityViolationResponse(
                        record_kind=v.record_kind, record_id=v.record_id, fact_id=v.fact_id
                    )
                    for v in check.listed
                ],
            )
            for check in report.checks
        ],
        not_covered=list(report.not_covered),
    )


@router.get(
    "/integrity",
    operation_id="getIntegrityReport",
    summary="Check that the evidence and provenance records are intact",
    description=(
        "Runs every integrity check over the whole database, reading one snapshot, and reports for "
        "each how many rows it examined and how many broke it. `limit` caps how many violations "
        "of each check are listed, never how many are counted. A check that could not run says "
        "`not_run` and why; it is never reported as passed, and the report is `passed` only when "
        "every check ran and none found a violation. The report holds codes, counts, and record "
        "ids: no document text and no model content. `not_covered` names what these checks do "
        "not look at. Nothing is repaired. Refused with 503 `schema_out_of_date` when a migration "
        "is not applied."
    ),
    response_model=IntegrityReportResponse,
    responses=problem_responses(503),
)
def get_integrity_report(
    response: Response,
    db: Annotated[Database, Depends(get_database)],
    limit: Annotated[
        int, Query(ge=0, le=MAX_LIMIT, description="Violations to list per check")
    ] = DEFAULT_LIMIT,
) -> IntegrityReportResponse:
    report = integrity_service.run_checks(
        db, limit=limit, statement_timeout_ms=API_STATEMENT_TIMEOUT_MS
    )
    response.headers["Cache-Control"] = "private, no-store"
    return report_response(report)
