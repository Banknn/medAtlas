# Developer commands. Run `make help`. Everything here is a thin wrapper around the underlying tools,
# so you can always run those directly (see README.md).

SHELL := /bin/bash
.DEFAULT_GOAL := help

# Load .env if present (it is git-ignored; see .env.example). Variables are exported to every command.
ifneq (,$(wildcard .env))
include .env
export
endif

# Fall back to the project-local development database when .env does not define these.
MEDATLAS_DATABASE_URL ?= postgresql://medatlas:medatlas@127.0.0.1:54329/medatlas
MEDATLAS_TEST_ADMIN_URL ?= postgresql://medatlas:medatlas@127.0.0.1:54329/postgres
export MEDATLAS_DATABASE_URL MEDATLAS_TEST_ADMIN_URL

.PHONY: help
help: ## List available commands
	@grep -E '^[a-zA-Z0-9_-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-16s %s\n", $$1, $$2}'

# --- Setup ---------------------------------------------------------------------------------------
.PHONY: setup
setup: ## Install backend and web dependencies
	cd backend && uv sync
	cd web && pnpm install --frozen-lockfile

# --- Database ------------------------------------------------------------------------------------
.PHONY: db-start db-stop db-status db-reset db-psql migrate seed terminology
db-start: ## Start the project-local PostgreSQL (creates it on first use)
	scripts/db.sh start
db-stop: ## Stop the project-local PostgreSQL
	scripts/db.sh stop
db-status: ## Show whether PostgreSQL is accepting connections
	scripts/db.sh status
db-reset: ## DESTROY and recreate the local development database cluster
	scripts/db.sh reset
db-psql: ## Open psql on the development database
	scripts/db.sh psql
migrate: ## Apply pending database migrations
	cd backend && uv run python -m medatlas migrate
seed: ## Load the hand-authored synthetic fixtures (safe to repeat; needs migrate)
	cd backend && uv run python -m medatlas seed
terminology: ## Load the sample concepts and the unit subset (safe to repeat; needs migrate)
	cd backend && uv run python -m medatlas terminology load

# --- Run -----------------------------------------------------------------------------------------
.PHONY: api web worker
api: ## Run the API with auto-reload on http://127.0.0.1:8000
	cd backend && uv run python -m medatlas serve --reload
web: ## Run the web dev server on http://127.0.0.1:5173 (proxies /api to the API)
	cd web && pnpm dev --host 127.0.0.1
worker: ## Run the worker that executes queued processing runs, such as parsing (Ctrl-C to stop)
	cd backend && uv run python -m medatlas worker

.PHONY: eval
eval: ## Run the smoke evaluation over recorded answers and print its scores (needs migrate)
	cd backend && uv run python -m medatlas eval run

.PHONY: eval-extraction
eval-extraction: ## Score condition extraction on the golden notes over recorded answers (needs migrate)
	cd backend && uv run python -m medatlas eval extraction

.PHONY: eval-mapping
eval-mapping: ## Score term matching on the golden wordings over recorded replies (needs migrate)
	cd backend && uv run python -m medatlas eval mapping

.PHONY: synthetic
synthetic: ## Generate a small demo batch of invented subjects and documents (safe to repeat; needs migrate)
	cd backend && uv run python -m medatlas synthetic generate --seed 1 --subjects 3 --documents-per-subject 4 --noise 1 --purpose research

.PHONY: eval-synthetic
eval-synthetic: ## Run the generated datasets through the pipeline with a perfect reader of their key (needs migrate)
	cd backend && uv run python -m medatlas eval extraction --oracle --golden-file fixtures/evaluation/synthetic-seed1-6x4-noise0.json
	cd backend && uv run python -m medatlas eval extraction --oracle --golden-file fixtures/evaluation/synthetic-seed1-6x4-noise3.json

.PHONY: eval-retrieval
eval-retrieval: ## Score keyword search on the queries the two checked-in generated datasets give (makes their evaluation batches, then parses and chunks them; keyword search only: semantic and hybrid need --methods, by hand, and then the guarded embed stage with the fake test-only embedder, and --comparison <frozen queries file> with all three methods also sets them against chance; needs migrate; refuses unless the database is named medatlas_eval_*, MEDATLAS_CONFIRM_WRITE_TO_DATABASE is exactly that name, and MEDATLAS_STORAGE_DIR is an absolute path inside the temporary directory)
	cd backend && uv run python -m medatlas eval retrieval --golden-file fixtures/evaluation/synthetic-seed1-6x4-noise0.json
	cd backend && uv run python -m medatlas eval retrieval --golden-file fixtures/evaluation/synthetic-seed1-6x4-noise3.json

.PHONY: integrity
integrity: ## Check the evidence and provenance records (needs migrate; exit 0 clean, 1 violations, 2 not run)
	cd backend && uv run python -m medatlas integrity check

# --- API contract --------------------------------------------------------------------------------
.PHONY: api-spec
api-spec: ## Regenerate openapi/openapi.json and the web API types after changing the API
	cd backend && uv run python scripts/export_openapi.py
	cd web && pnpm gen:api

# --- Checks --------------------------------------------------------------------------------------
.PHONY: lint test check check-backend check-web
lint: ## Lint and format-check backend and web
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy
	cd web && pnpm lint && pnpm typecheck
test: ## Run all tests (needs `make db-start`)
	cd backend && uv run pytest
	cd web && pnpm test
check-backend:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
check-web:
	cd web && pnpm lint && pnpm typecheck && pnpm test && pnpm build && pnpm check:api
check: check-backend check-web ## Everything CI runs: lint, types, tests, build, contract drift
