# ADR-0011: Monorepo layout and local development with a project-local PostgreSQL

**Status:** Proposed (technology choice made in M1; awaiting confirmation by the project owner)

## Context
M1 must fix the repository layout and give every developer a one-command, offline, synthetic-data
development setup (ARCHITECTURE section 11). ARCHITECTURE originally proposed a Docker compose file for
PostgreSQL; on this project's reference machine Docker is not installed, while PostgreSQL 18 server
binaries are. Tests need a PostgreSQL that can create databases (ADR-0007).

## Decision
- **One repository (monorepo):**

  ```text
  backend/      Python package (src/medatlas/...), migrations/, scripts/, tests/
  web/          TypeScript app (src/{core,components,modules,pages})
  openapi/      the committed API contract (ADR-0010)
  scripts/      repository-level scripts (db.sh)
  docs/         project documentation, ADRs, milestone reports
  .github/      CI
  ```
- **Local database:** `scripts/db.sh` creates and manages a **project-local PostgreSQL cluster** in the
  git-ignored `.local/postgres`, on `127.0.0.1:54329`, TCP only, password-authenticated with a
  development-only password. It uses PostgreSQL 16 or newer server binaries found on PATH or in common
  install locations and never touches other PostgreSQL installations. The same cluster serves the dev
  database and the throwaway test databases.
- **Commands:** a `Makefile` wraps everything (`make setup | db-start | migrate | api | web | check`);
  each target is a thin call to the underlying tool, documented in `README.md`.
- **Configuration:** environment variables only, prefixed `MEDATLAS_` (and `VITE_` for the web build),
  with a committed `.env.example` and a git-ignored `.env`. In development the browser talks to the Vite
  dev server, which proxies `/api` to the API, so no CORS configuration is needed.
- **CI:** GitHub Actions runs the same checks as `make check`, with a `postgres:18` service container.
- **Optional Docker:** a compose file is not shipped in M1 because it cannot be verified on the reference
  machine; it can be added by amendment, since CI already shows the container route.

## Alternatives considered
- **Docker compose for PostgreSQL (the original plan):** the most portable route and standard in CI, but it
  requires Docker everywhere and was not testable here.
- **A shared system PostgreSQL:** simplest to describe, but couples the project to machine state and risks
  clobbering other databases.
- **Embedded or temporary Postgres libraries:** extra dependencies per language for what `initdb` does.
- **Separate repositories for backend and web:** looser coupling but splits the contract change into
  coordinated pull requests; the contract drift checks assume one repository.

## Why
A project-local cluster is hermetic, needs no container runtime, starts in seconds, and is exactly the
PostgreSQL the tests and the app use. A monorepo keeps contract, backend, frontend, and docs changing
together.

## Consequences
- Developers need PostgreSQL 16+ server binaries installed (documented; CI uses a container).
- The development password is public by design; the cluster must never be exposed beyond localhost.
- `scripts/db.sh` is bash and tested only on macOS here; Linux paths are included but unverified.
- `make` targets assume GNU Make 3.81 or newer.

## What would justify revisiting
Developers without a local PostgreSQL install, onboarding friction, a need for services beyond
PostgreSQL (then add compose), or Windows support.
