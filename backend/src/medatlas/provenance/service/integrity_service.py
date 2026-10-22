"""Running the integrity checks and assembling their report (ADR-0022, D2 and D4).

The checks run in one read-only snapshot of the database, so the counts of different checks agree
with each other. A check that errors or times out is reported as `not_run`; it is never counted as
a pass. When a migration on disk is not applied, nothing is run at all, because the checks read
tables that may not exist or may not mean what they should (`schema_out_of_date`).

The service only reads and reports. It repairs nothing and writes nothing, and it logs the code of a
check and the class of an error, never a row or a message from the database.
"""

import logging
from collections.abc import Collection
from datetime import UTC, datetime

import psycopg
from psycopg import errors as pg_errors

from medatlas.platform import migrations
from medatlas.platform.db import Connection, Database
from medatlas.platform.errors import AppError
from medatlas.provenance.repo import integrity_repo
from medatlas.provenance.type.integrity import (
    CHECKS,
    DEFAULT_LIMIT,
    NOT_COVERED,
    CheckDefinition,
    CheckResult,
    IntegrityReport,
    NotRunReason,
    ReportStatus,
)

logger = logging.getLogger("medatlas.provenance")


def _schema_out_of_date() -> AppError:
    return AppError(
        "schema_out_of_date",
        "The database schema is not up to date, so the integrity checks were not run",
        status_code=503,
    )


def _not_run(definition: CheckDefinition, reason: NotRunReason) -> CheckResult:
    return CheckResult(
        code=definition.code,
        group=definition.group,
        unit=definition.unit,
        status="not_run",
        not_run_reason=reason,
        examined=0,
        violations=0,
        listed=(),
    )


def _run_one(conn: Connection, definition: CheckDefinition, limit: int) -> CheckResult:
    try:
        # A savepoint: when one check fails the snapshot stays usable for the next.
        with conn.transaction():
            examined = integrity_repo.count_examined(conn, definition.code)
            violations = integrity_repo.count_violations(conn, definition.code)
            listed = (
                integrity_repo.list_violations(conn, definition.code, definition.record_kind, limit)
                if violations > 0 and limit > 0
                else []
            )
    except pg_errors.QueryCanceled:
        logger.warning("an integrity check timed out", extra={"fields": {"check": definition.code}})
        return _not_run(definition, "timed_out")
    except psycopg.Error:
        # The class and frames are logged, not the message: a driver's message can hold row values.
        logger.warning(
            "an integrity check could not run",
            extra={"fields": {"check": definition.code}},
            exc_info=True,
        )
        return _not_run(definition, "check_failed")
    return CheckResult(
        code=definition.code,
        group=definition.group,
        unit=definition.unit,
        status="failed" if violations > 0 else "passed",
        not_run_reason=None,
        examined=examined,
        violations=violations,
        listed=tuple(listed),
    )


def _status(results: Collection[CheckResult]) -> ReportStatus:
    if any(result.status == "failed" for result in results):
        return "failed"
    if any(result.status == "not_run" for result in results):
        return "not_run"
    return "passed"


def run_checks(
    db: Database,
    *,
    limit: int = DEFAULT_LIMIT,
    statement_timeout_ms: int | None = None,
    expected_migrations: Collection[str] | None = None,
) -> IntegrityReport:
    """Run every check in the catalog and report. Raises `schema_out_of_date` (503) first if a
    migration on disk is not applied.

    `limit` caps how many violations of each check are listed, never how many are counted.
    `statement_timeout_ms` bounds each query (None: unbounded, for the command line).
    """
    expected = set(
        migrations.available_ids() if expected_migrations is None else expected_migrations
    )
    with db.transaction() as conn:
        if not expected <= integrity_repo.applied_migration_ids(conn):
            raise _schema_out_of_date()
    with db.transaction() as conn:
        integrity_repo.begin_snapshot(conn, statement_timeout_ms)
        results = tuple(_run_one(conn, definition, limit) for definition in CHECKS)
    report = IntegrityReport(
        status=_status(results),
        checked_at=datetime.now(UTC),
        limit=limit,
        checks=results,
        not_covered=NOT_COVERED,
    )
    logger.info(
        "integrity checks finished",
        extra={
            "fields": {
                "status": report.status,
                "checks_failed": sum(1 for r in results if r.status == "failed"),
                "checks_not_run": sum(1 for r in results if r.status == "not_run"),
                "violations": sum(r.violations for r in results),
            }
        },
    )
    return report
