"""Types for the health module: the domain report and the API response."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool


@dataclass(frozen=True)
class HealthReport:
    """Domain result of a health check."""

    version: str
    checked_at: datetime
    checks: tuple[CheckResult, ...]

    @property
    def ok(self) -> bool:
        return all(check.ok for check in self.checks)


class CheckResponse(BaseModel):
    name: str
    status: Literal["ok", "failed"]


class HealthResponse(BaseModel):
    """API response for GET /api/v1/health. Contains no connection details or error messages."""

    status: Literal["ok", "unavailable"]
    version: str
    checked_at: datetime
    checks: list[CheckResponse]
