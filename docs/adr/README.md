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
| [0009](0009-frontend-react-typescript-vite.md) | Frontend with React, TypeScript, Vite | Accepted (typeface amendment accepted 2026-10-13) |
| [0010](0010-code-first-openapi-contract.md) | Code-first OpenAPI contract with generated types | Accepted |
| [0011](0011-local-development-and-repository-layout.md) | Monorepo layout and project-local PostgreSQL | Accepted |
| [0012](0012-document-storage-content-addressed-local-files.md) | Document storage in a local, content-addressed directory | Accepted |
| [0013](0013-processing-runs-and-the-worker.md) | Processing runs, the worker, and how stages are handed to it | Accepted |

ADR-0006 to ADR-0011 are the technology decisions made in M1. They were written as `Proposed` and
accepted by the project owner on 2026-10-03, after being checked against the implemented foundation
(see [`../milestones/M1.md`](../milestones/M1.md)). Their decisions were not changed.

ADR-0012 was written in M2 as `Proposed` and accepted by the project owner on 2026-10-03, after being checked
against the implementation: it records how original document bytes are stored, which ARCHITECTURE section 13 left
open for the ingestion milestone. Its decisions were not changed.

ADR-0013 was written in M3 as `Proposed` and accepted by the project owner on 2026-10-13, after being checked
against the implementation: it records how the worker claims runs, how attempts and failures are represented, and
how stages are handed to a generic worker, which ADR-0004 left to M3 (ADR-0004 carries a dated pointer to it; its
own decision is unchanged). Its decisions were not changed. It notes that the fixed 10-minute run lease suits only
stages shorter than that, which M5a (model calls) must revisit.

The typeface amendment to ADR-0009 (2026-10-03) was written as `Proposed` in M2 and accepted by the project owner
on 2026-10-13. The fonts had already shipped with M2, so accepting it changed no code. No ADR is `Proposed` now.
