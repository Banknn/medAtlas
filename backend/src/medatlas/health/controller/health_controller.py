"""HTTP boundary for health: call the service, map the result to the response type."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from medatlas import __version__
from medatlas.health.service import health_service
from medatlas.health.type.health import CheckResponse, HealthReport, HealthResponse
from medatlas.platform import migrations
from medatlas.platform.db import Database
from medatlas.platform.deps import get_database

router = APIRouter(tags=["health"])


def _to_response(report: HealthReport) -> HealthResponse:
    return HealthResponse(
        status="ok" if report.ok else "unavailable",
        version=report.version,
        checked_at=report.checked_at,
        checks=[
            CheckResponse(name=check.name, status="ok" if check.ok else "failed")
            for check in report.checks
        ],
    )


@router.get(
    "/health",
    operation_id="getHealth",
    summary="Report whether the service can serve requests",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse, "description": "A check failed"}},
)
def get_health(
    response: Response, db: Annotated[Database, Depends(get_database)]
) -> HealthResponse:
    report = health_service.check_health(db, migrations.available_ids(), __version__)
    if not report.ok:
        response.status_code = 503
    return _to_response(report)
