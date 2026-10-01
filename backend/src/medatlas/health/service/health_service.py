"""Health check workflow: is the database reachable, and is the schema fully migrated?"""

import logging
from collections.abc import Sequence
from datetime import UTC, datetime

from medatlas.health.repo import health_repo
from medatlas.health.type.health import CheckResult, HealthReport
from medatlas.platform.db import Database

logger = logging.getLogger(__name__)


def check_health(db: Database, expected_migrations: Sequence[str], version: str) -> HealthReport:
    """Report on the database and migrations. Never raises: a health check reports failure instead.

    The broad ``except`` is deliberate for that reason. The exception class and stack frames are
    logged (never the message, see platform/logging.py); the caller sees only a failed check.
    """
    database_ok = False
    migrations_ok = False
    try:
        with db.transaction() as conn:
            database_ok = health_repo.ping(conn)
            applied = set(health_repo.applied_migration_ids(conn))
            migrations_ok = database_ok and set(expected_migrations) <= applied
    except Exception:
        logger.warning("health check could not query the database", exc_info=True)
    return HealthReport(
        version=version,
        checked_at=datetime.now(UTC),
        checks=(
            CheckResult(name="database", ok=database_ok),
            CheckResult(name="migrations", ok=migrations_ok),
        ),
    )
