# ADR-0006: Backend in Python with FastAPI

**Status:** Proposed (technology choice made in M1; awaiting confirmation by the project owner)

## Context
M1 must choose the backend language, framework, and tooling. The backend must follow the
`type/ repo/ service/ controller/` module layout, stay easy to read, generate an inspectable API
contract, and support later work: document parsing (M3), AI provider calls (M4+), embeddings (M12),
evaluation (M4, M17), synthetic data (M10), and FHIR mapping (M18).

## Decision
- **Python 3.13** with **FastAPI** (sync endpoints) and **uvicorn**; request/response types are
  **pydantic** models in each module's `type/`.
- Tooling: **uv** (dependencies, virtualenv, Python version), **ruff** (lint and format),
  **mypy --strict** (types), **pytest** (tests). HTTP tests use Starlette's `TestClient`
  (`httpx2`).
- Handlers are plain `def` functions run in a threadpool, with a synchronous database driver
  (ADR-0007). No async code in M1.
- The app is assembled explicitly in `app.py`; controllers reach shared infrastructure through small,
  named FastAPI dependencies.

## Alternatives considered
- **TypeScript (Fastify/Hono/Nest):** one language across the stack and shared tooling. Rejected because
  later milestones lean on document parsing, evaluation, and data-processing libraries where Python's
  ecosystem is much stronger, and because FastAPI generates the OpenAPI contract directly from the typed
  models (ADR-0010).
- **Java/Kotlin (Spring):** mature and strongly typed, but heavy for this team size, with more ceremony
  and framework magic, and no build tool was installed locally.
- **Django:** batteries included, but its ORM-and-apps model conflicts with explicit SQL and the module
  layout (ADR-0007).
- **Async FastAPI:** better raw concurrency, but adds colouring and complexity that nothing in the
  research workload needs; long work runs in the worker (ADR-0001).

## Why
Python gives the strongest ecosystem for the AI and data work ahead; FastAPI plus pydantic make API types
explicit and generate the contract; sync code keeps control flow straightforward to trace, which AGENTS.md
prioritizes. AI providers sit behind an interface (ADR-0003), so the language choice does not couple the
domain to any vendor.

## Consequences
- Two languages in the repository (Python and TypeScript); the contract (ADR-0010) is the seam.
- FastAPI's dependency injection and automatic validation are mild framework behavior; we keep it to
  `Depends` for infrastructure and pydantic for boundary validation, and override the error shape
  (`platform/errors.py`) so validation errors never echo input.
- Static typing is by convention plus mypy, not the compiler; CI enforces it.
- FastAPI 0.142 nests included routers, so matched route templates are not available to middleware; the
  access log records the request path instead (identifiers only, never content).

## What would justify revisiting
Sustained need for high-concurrency I/O in the API process (move selected endpoints to async), a decision
to unify on TypeScript because the Python-specific libraries did not materialize, or FastAPI losing
maintenance.
