# Architecture Decision Records

Significant decisions are recorded here (AGENTS.md §11). One file per decision, numbered, never deleted:
a reversed decision gets a new ADR that supersedes the old one.

**Statuses:** `Proposed` (written, awaiting human confirmation) · `Accepted` · `Superseded by ADR-NNNN`.
Agents write ADRs as `Proposed`; an ADR becomes `Accepted` only when the project owner confirms it.
Later changes to an accepted ADR are recorded in a dated `Amendments` section, never by silent edits.

**Format:** Status · Context · Decision · Consequences · Alternatives considered.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-modular-monolith-with-worker.md) | Modular monolith with API and worker processes | Accepted |
| [0002](0002-fact-state-model-and-append-only-history.md) | Fact state model and append-only history | Accepted (amended 2026-10-01) |
| [0003](0003-ai-output-trust-boundary.md) | AI output trust boundary: application-located evidence | Accepted (amended 2026-10-01) |
| [0004](0004-postgres-backed-job-queue.md) | Postgres-backed job queue via `processing_run` | Accepted |
| [0005](0005-unassigned-documents-and-subject-assignment.md) | Unassigned documents and subject assignment | Accepted |
| [0006](0006-backend-python-and-fastapi.md) | Backend in Python with FastAPI | Accepted |
| [0007](0007-database-access-psycopg-plain-sql.md) | Database access with psycopg and plain SQL | Accepted |
| [0008](0008-sql-migrations-with-yoyo.md) | SQL-file migrations applied by yoyo-migrations | Accepted |
| [0009](0009-frontend-react-typescript-vite.md) | Frontend with React, TypeScript, Vite | Accepted (typeface amendment proposed 2026-10-03) |
| [0010](0010-code-first-openapi-contract.md) | Code-first OpenAPI contract with generated types | Accepted |
| [0011](0011-local-development-and-repository-layout.md) | Monorepo layout and project-local PostgreSQL | Accepted |
| [0012](0012-document-storage-content-addressed-local-files.md) | Document storage in a local, content-addressed directory | Accepted |

ADR-0006 to ADR-0011 are the technology decisions made in M1. They were written as `Proposed` and
accepted by the project owner on 2026-10-03, after being checked against the implemented foundation
(see [`../milestones/M1.md`](../milestones/M1.md)). Their decisions were not changed.

ADR-0012 was written in M2 as `Proposed` and accepted by the project owner on 2026-10-03, after being checked
against the implementation: it records how original document bytes are stored, which ARCHITECTURE section 13 left
open for the ingestion milestone. Its decisions were not changed.

One amendment is still `Proposed`: the typeface change in ADR-0009 (2026-10-03). It becomes accepted only when the
project owner confirms it.
