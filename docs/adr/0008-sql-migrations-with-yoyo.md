# ADR-0008: SQL-file migrations applied by yoyo-migrations

**Status:** Proposed (technology choice made in M1; awaiting confirmation by the project owner)

## Context
AGENTS.md requires explicit, versioned, reproducible migrations and no silent schema changes. ADR-0007
chose plain SQL. ARCHITECTURE section 3.4 requires one linear migration history, forward-only, applied
from empty in CI, with each migration naming its owning module.

## Decision
- Migrations are numbered `.sql` files in `backend/migrations/` (`0001_baseline.sql`, `0002_...`), written
  by hand, applied in order by **yoyo-migrations** through `python -m medatlas migrate`.
- **Forward-only:** no rollback files. A mistake is fixed by a new migration.
- yoyo records applied migrations in its own ledger tables (`_yoyo_*`, `yoyo_lock`) and takes a database
  lock, so concurrent runs are safe and re-running applies nothing.
- Each migration declares its dependency (`-- depends: <previous id>`) and, from M2 on, states the owning
  module in a header comment.
- The health check verifies that every migration on disk is recorded as applied (readiness).
- Tests: apply from empty, re-run is a no-op, file naming is contiguous and forward-only.

## Alternatives considered
- **Alembic:** the Python standard, but tied to SQLAlchemy conventions and autogeneration we do not use
  (ADR-0007); its Python-script migrations are less inspectable than SQL.
- **dbmate / Flyway / golang-migrate:** good SQL-first tools, but add a non-Python binary or a JVM to
  every developer machine and CI job.
- **A custom runner (about 80 lines):** simplest dependency-wise, but reimplements locking and ledgers
  that a maintained tool provides.

## Why
yoyo is SQL-first, installs with the backend, supports psycopg 3, and was verified here to apply from
empty, re-run as a no-op, and report pending migrations. Because migrations are plain SQL files, switching
tools later is cheap.

## Consequences
- yoyo identifies a migration by its id, **not by file content**: editing an already-applied migration is
  not detected by the tool. Convention (never edit an applied migration) and review guard this.
- yoyo prints result sets of `SELECT` statements; migrations should avoid them.
- yoyo has no type information (a documented mypy override) and a smaller community than Alembic.
- The health repository reads yoyo's ledger table; changing tools means changing that one query.

## What would justify revisiting
An edited-applied-migration incident, yoyo becoming unmaintained or incompatible with a supported
PostgreSQL or Python version, or a need for tool features (for example squashing) we would otherwise
rebuild. A content-checksum check is the first mitigation to consider.
