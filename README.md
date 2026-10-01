# MedAtlas

A research and engineering platform for turning medical documents into structured, traceable,
evidence-linked data under AI assistance. **It is not a clinical tool**: it does not diagnose, recommend
treatment, or support clinical decisions, and it uses **synthetic data only**.

Status: **M1 (Foundation) is complete.** The application is a runnable skeleton: an API with a health
check, a PostgreSQL schema baseline, and a web shell. No medical functionality exists yet. See
[`docs/ROADMAP.md`](docs/ROADMAP.md).

## Documentation

| Read | For |
|---|---|
| [`AGENTS.md`](AGENTS.md) | Engineering rules every contributor and AI agent follows |
| [`docs/PROJECT.md`](docs/PROJECT.md) | What MedAtlas is and why it exists |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | System, modules, API, testing, local development |
| [`docs/DATA-MODEL.md`](docs/DATA-MODEL.md) | Conceptual data model |
| [`docs/AI-ARCHITECTURE.md`](docs/AI-ARCHITECTURE.md) | How AI is used and constrained |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Milestone plan |
| [`docs/adr/`](docs/adr/README.md) | Architecture decision records |
| [`docs/milestones/`](docs/milestones/) | What each completed milestone delivered |

## Repository layout

```text
backend/    Python API (src/medatlas/<module>/{type,repo,service,controller}), migrations/, tests/
web/        TypeScript app (src/{core,components,modules,pages})
openapi/    the committed API contract (generated from the backend)
scripts/    db.sh: the project-local PostgreSQL
docs/       documentation, ADRs, milestone reports
```

## Prerequisites

- **PostgreSQL 16 or newer server binaries** (`initdb`, `pg_ctl`), for example `brew install postgresql@18`.
  They are used to create a private cluster inside this repository; nothing else on your machine is touched.
- **[uv](https://docs.astral.sh/uv/)** (installs Python 3.13 and the backend dependencies).
- **Node.js 22 or newer** and **[pnpm](https://pnpm.io/)**.
- GNU Make (the macOS default works).

## First run

```bash
cp .env.example .env     # optional: the defaults already match the local database
make setup               # install backend and web dependencies
make db-start            # create and start the project-local PostgreSQL (127.0.0.1:54329)
make migrate             # apply database migrations
```

Then, in two terminals:

```bash
make api                 # API on http://127.0.0.1:8000
make web                 # web app on http://127.0.0.1:5173
```

Open <http://127.0.0.1:5173>. The **System status** page asks the API for `GET /api/v1/health`, which
reports whether the database is reachable and migrations are applied. You can call it directly:

```bash
curl http://127.0.0.1:8000/api/v1/health
```

Stop the database with `make db-stop`. `make db-reset` destroys and recreates it (development data only).

## Everyday commands

| Command | What it does |
|---|---|
| `make help` | List all commands |
| `make check` | Everything CI runs: lint, types, tests, build, API-contract drift |
| `make test` | Backend and web tests (needs `make db-start`) |
| `make lint` | Lint, format check, and type check |
| `make migrate` | Apply pending migrations |
| `make api-spec` | Regenerate `openapi/openapi.json` and the web API types after changing the API |
| `make db-psql` | Open `psql` on the development database |

Each target wraps a plain tool you can run yourself: `uv run pytest`, `uv run ruff check .`,
`pnpm test`, `pnpm lint`, and so on, from `backend/` or `web/`.

## Configuration

All configuration is through environment variables (see [`.env.example`](.env.example)). The backend
refuses to start with a clear message if `MEDATLAS_DATABASE_URL` is missing or invalid. The web dev
server proxies `/api` to the API, so no CORS setup is needed in development.

## Working on the project

- One milestone at a time, in the order in [`docs/ROADMAP.md`](docs/ROADMAP.md). Do not build ahead.
- Change the API by editing the backend, then run `make api-spec` and commit the regenerated
  `openapi/openapi.json` and `web/src/core/api/schema.d.ts`. CI fails if they drift.
- Add a database change as a new numbered SQL file in `backend/migrations/`. Never edit a migration that
  has been applied anywhere.
- Never put real patient data anywhere in the repository, including tests, fixtures, and logs.
