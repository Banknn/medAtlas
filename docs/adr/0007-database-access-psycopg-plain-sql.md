# ADR-0007: Database access with psycopg and plain SQL, tested against real PostgreSQL

**Status:** Proposed (technology choice made in M1; awaiting confirmation by the project owner)

## Context
AGENTS.md requires an explicit, inspectable database: queries easy to find and read, constraints in the
database, JSONB only where allowed. Repositories must be persistence-only. We need a driver, a pool, a
transaction model, and a testing strategy.

## Decision
- **psycopg 3** with **psycopg_pool**, plain SQL strings in `repo/` modules, rows returned as dicts
  (`dict_row`). No ORM and no query builder.
- A small `Database` class in `platform/db.py` owns the pool. **Services** open transactions with
  `db.transaction()`; repositories receive the connection and never open or commit transactions. A
  cross-module workflow uses one transaction opened by the caller (DATA-MODEL, table ownership).
- **Tests use a real PostgreSQL**, never a mock or SQLite. Each database test gets a throwaway database
  (`CREATE DATABASE ... ; DROP DATABASE ... WITH (FORCE)`); the session shares one migrated database for
  read-only tests. Migrations are applied from empty in tests (ADR-0008).
- Repository functions may return pydantic/dataclass types or dict rows; SQL column names stay visible at
  the call site.

## Alternatives considered
- **SQLAlchemy ORM:** productive, but entity mapping and implicit loading hide the SQL and pull the
  schema toward the model classes; against the "inspectable" and "database is the source of truth" goals.
- **SQLAlchemy Core / a query builder (e.g., Pypika):** more composable, but another abstraction to learn
  where plain SQL is clearer for a modest query count.
- **asyncpg / async psycopg:** unnecessary while handlers are sync (ADR-0006).
- **Mocked repositories in service tests:** fast but cannot verify constraints, which the architecture
  relies on (AGENTS.md section 5).

## Why
Plain SQL keeps every query greppable and reviewable, constraints and transactions behave exactly as in
production, and psycopg 3 is the actively developed standard driver with pooling and typed row factories.

## Consequences
- SQL is not type-checked at compile time; correctness comes from tests against a real database.
- Repetitive mapping code for larger entities; mitigated by small row-to-type helpers when it appears.
- Developers need PostgreSQL available for tests (ADR-0011).

## What would justify revisiting
Query volume or dynamic filtering growing to where hand-written SQL becomes error-prone (consider a query
builder, not an ORM), or measured need for async database access.
