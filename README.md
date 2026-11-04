# MedAtlas

A research and engineering platform for turning medical documents into structured, traceable,
evidence-linked data under AI assistance. **It is not a clinical tool**: it does not diagnose, recommend
treatment, or support clinical decisions, and it uses **synthetic data only**.

Status: **M1 to M12 are complete, and the development phase has been on hold since 2026-11-04.** M12 (Semantic & Hybrid Retrieval) was closed by the Owner on 2026-11-03.
M13 has not started and no next milestone is authorized; the hold is a project status, not a milestone, and nothing here is a claim of production readiness (see the hold record in
[`docs/ROADMAP.md`](docs/ROADMAP.md), section 8). The rest of this paragraph describes what the application does. You can create
synthetic subjects, upload synthetic documents (text and Markdown) with an optional recorded document date, keep every
version exactly as uploaded, assign documents to subjects with a recorded history, have a background worker split a version
into sections and paragraphs, and then ask a model to list the **conditions**, **measurements** (observations),
**medication statements**, **procedures**, and **events** the document mentions, with the time of each kind but a condition (relative times
are worked out only from the recorded document date). Each result starts as an **unverified,
AI-extracted** suggestion with the exact words it came from. A person can then **review** it: the **Review** page puts a
fact beside the paragraph it points to, and a reviewer can verify it, correct it (the model's original is kept as revision 1),
reject it (it is kept for the record and left out of the usual lists), or reopen an earlier decision, with every decision and
reason kept. Verified means a reviewer confirmed the fact against the document; it never means the statement is true. A
medication statement, like a procedure the document says is planned, is information from a document, never an order, and the application never diagnoses or advises. Nothing
is ever verified automatically. A subject's page opens its **Timeline**: the facts that have a date in the order of the time each says it happened, to the
precision the document gave (a year is not drawn as a day), and, apart, the facts that have no place on the line, each saying why. The order says when
documents state that things happened, and nothing about cause or care. Once terminology is loaded (`make terminology`), the words of those facts can also be **matched to
concepts** of a coding system: the same words, or a synonym the loaded file lists, are matched without a model, and a model is asked only
about what is left and may choose only from the concepts it is shown. A match is an unverified suggestion beside the fact's own words
(which never change), and a person verifies or rejects it on the **Terminology** pages; the sample codes are invented for MedAtlas and
stand for no standard. By default the "model" is an offline replay of recorded sample answers; a real
model (the Anthropic API) is optional and sends the document text (for matching, the words of facts) off this machine, so use it only with synthetic
documents. Any fact opens **Where this fact came from**: its document and the hash of its bytes, the words that support it, every extraction and recorded model call that
found it, and every decision and revision. **Data health** (and `make integrity`) checks that the evidence and provenance records are intact, and says what it does
not look at. **Synthetic data** (and `make synthetic`) generates invented subjects and documents from a seed, deterministically, together with an answer key for evaluation; a batch made for
evaluation is kept out of the usual lists. **Search** (a subject's page opens it) finds the exact words of one subject's documents and facts, in two lists that are never merged: the passages of the versions a person has prepared for search, with the words that matched marked and a link to the passage in the document, and the facts whose current words contain them, each with its state; a match says the words are there, not that the thing is so, and searching by words has no stemming, synonym, or semantic search. Since M12 a subject can also be searched with two test-only modes, **By meaning (test-only)** and **By words and meaning (test-only)**, which rank passages with a fake embedder that compares patterns of characters and does not understand words, languages, or medicine (see the [Playbook](docs/PLAYBOOK.md)). Nothing is interpreted yet. See [`docs/ROADMAP.md`](docs/ROADMAP.md).

## Documentation

| Read | For |
|---|---|
| [`AGENTS.md`](AGENTS.md) | Engineering rules every contributor and AI agent follows |
| [`docs/PLAYBOOK.md`](docs/PLAYBOOK.md) | How to use the application today (user guide) |
| [`docs/PROJECT.md`](docs/PROJECT.md) | What MedAtlas is and why it exists |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | System, modules, API, testing, local development |
| [`docs/DATA-MODEL.md`](docs/DATA-MODEL.md) | Conceptual data model |
| [`docs/PARSING.md`](docs/PARSING.md) | How a document becomes sections and paragraphs: segment kinds, paths, parsers |
| [`docs/AI-ARCHITECTURE.md`](docs/AI-ARCHITECTURE.md) | How AI is used and constrained, and the provider interface |
| [`docs/TERMINOLOGY.md`](docs/TERMINOLOGY.md) | How the words of facts are matched to concepts: the terminology files and loader, the matching rules, the model's part and its checks, units and conversions, review, limitations |
| [`docs/EXTRACTION.md`](docs/EXTRACTION.md) | How facts (conditions, observations, medication statements, procedures, events) and their times are extracted, validated, and stored; the golden evaluation; limitations |
| [`docs/EVALUATION.md`](docs/EVALUATION.md) | The evaluation harness: datasets, recorded answers, scores, `make eval`, `make eval-extraction`, `make eval-mapping`, `make eval-retrieval` |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Milestone plan |
| [`docs/adr/`](docs/adr/README.md) | Architecture decision records |
| [`docs/milestones/`](docs/milestones/) | What each completed milestone delivered |

## Repository layout

```text
backend/    Python API and worker (src/medatlas/<module>/{type,repo,service,controller}), migrations/, fixtures/ (synthetic documents, terminology files, the evaluation datasets, recorded AI answers), tests/
web/        TypeScript app (src/{core,components,modules,pages})
openapi/    the committed API contract (generated from the backend)
scripts/    db.sh: the project-local PostgreSQL; db-backup.sh: its backup and restore-check (through db.sh)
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
make seed                # optional: load a small set of hand-authored synthetic documents
make terminology         # optional: load the sample concepts and the unit subset, so terms can be matched
make synthetic           # optional: generate a small batch of invented subjects and documents from a seed
```

Then, in three terminals:

```bash
make api                 # API on http://127.0.0.1:8000
make worker              # the background worker that parses and extracts (needed for "Parse this version" and "Extract facts")
make web                 # web app on http://127.0.0.1:5173
```

If you already have a development database from an earlier milestone, run `make migrate` again: M5a adds the fact
tables and new columns on the run and AI-call tables (migrations 0010 to 0012), M5b adds the document date and the
observation, medication statement, and time tables (migrations 0013 and 0014), M6 adds the verification decisions and
lets a fact's state follow them (migration 0015), M7 adds the coding systems, concepts, and mappings and lets a decision be about a
mapping (migration 0016), M8 adds procedures and events (migration 0017), M10 lets a batch record the generator that made it and a subject be an evaluation subject (migration 0018), M11 adds the text chunks and the full-text indexes (migration 0019), M12 adds the embeddings and the `embed` stage (migration 0020), and the **System status** page reports
the schema as out of date until you do. Existing versions have no document date (a version is immutable), and existing
facts are not changed: each stays unverified until a person decides.

Open <http://127.0.0.1:5173>. The interface is in Thai by default; the **TH / EN** switch in the header changes
it and the choice is remembered in the browser. **Documents** and **Subjects** are the working pages; open a
document and press **Read** on a version to parse and read it, then **Extract facts** to list the conditions, measurements, and
medication statements it mentions (the worker must be running; the document needs a subject), open **Review** to verify,
correct, or reject what was found. On the version page, **Match terms** then matches their words to concepts (loaded with `make
terminology`), and **Terminology** is where to look concepts up and review the matches. A subject's page has a **Timeline** button for the facts of all its documents in time order. The **System status**
page asks the API for `GET /api/v1/health`, which reports whether the database is reachable and migrations
are applied. You can call the API directly:

```bash
curl http://127.0.0.1:8000/api/v1/health
curl -F "file=@note.txt;type=text/plain" -F document_type=note http://127.0.0.1:8000/api/v1/documents
curl -X POST http://127.0.0.1:8000/api/v1/documents/<document-id>/versions/<version-id>/parse   # 202: queued
curl "http://127.0.0.1:8000/api/v1/processing-runs?document_version_id=<version-id>"             # its status
curl http://127.0.0.1:8000/api/v1/documents/<document-id>/versions/<version-id>/segments         # the result
curl -X POST http://127.0.0.1:8000/api/v1/documents/<document-id>/versions/<version-id>/extract # 202: queued (needs a subject)
curl http://127.0.0.1:8000/api/v1/documents/<document-id>/versions/<version-id>/facts           # the facts found (add ?fact_type=observation to limit them to one kind; rejected facts are left out unless ?include_rejected=true)
curl "http://127.0.0.1:8000/api/v1/review/facts?state=unverified"                                # the review queue
curl -X POST -H 'Content-Type: application/json' -d '{"decision":"verify","expected_decision_number":null}' \
     http://127.0.0.1:8000/api/v1/facts/<fact-id>/decisions                                      # one decision (verify, correct, reject, reopen)
curl http://127.0.0.1:8000/api/v1/facts/<fact-id>/history                                        # every decision and revision of a fact
curl -X POST http://127.0.0.1:8000/api/v1/documents/<document-id>/versions/<version-id>/normalize  # 202: queued (needs facts and loaded terminology)
curl http://127.0.0.1:8000/api/v1/documents/<document-id>/versions/<version-id>/mappings         # the words of the facts, each beside its concept
curl "http://127.0.0.1:8000/api/v1/terminology/concepts?q=blood"                                  # look concepts up
curl "http://127.0.0.1:8000/api/v1/review/mappings?state=unverified"                              # the mapping review queue
```

Developer commands for the AI layer (they need a migrated database; details in
[`docs/EVALUATION.md`](docs/EVALUATION.md)):

```bash
make eval                                                           # run the toy dataset over recorded answers
make eval-extraction                                                # score fact extraction on the golden notes (replay)
cd backend && uv run python -m medatlas ai show <invocation-id>     # one AI call's record (add --payload for its text)
cd backend && uv run python -m medatlas ai purge --older-than-days 30   # clear the stored text of old calls
cd backend && uv run python -m medatlas review export --output feedback.json   # the facts reviewers settled, as labelled cases (a new file; it holds document text)
```

The API contract is [`openapi/openapi.json`](openapi/openapi.json). Uploaded files are kept in
`.local/storage` (git-ignored; see [ADR-0012](docs/adr/0012-document-storage-content-addressed-local-files.md))
and the original of any version can be downloaded exactly as it was uploaded.

Stop the database with `make db-stop`. `make db-reset` destroys and recreates it (development data only).

Back up a database, and check that a backup restores, with `scripts/db.sh backup --database NAME --out DIR (--storage-dir DIR | --no-storage)` and
`scripts/db.sh restore-check BACKUP_DIR --into medatlas_scratch_SUFFIX`. The first only reads and never overwrites; the second restores only into a
new scratch database it creates and never touches an existing one. They read the password from `MEDATLAS_DB_PASSWORD`, else the `PGPASSWORD` you
exported, else the development default, and the client tools from `MEDATLAS_PG_BIN` or `PATH`. `scripts/db.sh backup --help` lists what they check and refuse; the steps for
bringing the development database to M7 are in [`docs/runbooks/dev-db-m7-migration.md`](docs/runbooks/dev-db-m7-migration.md). Its steps for the migrations were adapted and run on 2026-11-04 (migrations 0015 to 0020 are applied to the development database; the record is section 12 of that runbook); its terminology load (`make terminology`) has not been run.
Their real-run tests need PostgreSQL client tools of the server's major version and are **skipped, with the reason, where those are missing**, as CI is
configured today (installing them there is a deferred decision; a skipped test has not passed).

## Everyday commands

| Command | What it does |
|---|---|
| `make help` | List all commands |
| `make check` | Everything CI runs: lint, types, tests, build, API-contract drift |
| `make test` | Backend and web tests (needs `make db-start`) |
| `make lint` | Lint, format check, and type check |
| `make migrate` | Apply pending migrations |
| `make seed` | Load the synthetic fixtures in `backend/fixtures/synthetic/` (safe to repeat; run `make migrate` first) |
| `make terminology` | Load the sample concepts and the unit subset in `backend/fixtures/terminology/` (safe to repeat; run `make migrate` first) |
| `make worker` | Run the worker that executes queued processing runs (parsing, extraction, matching terms); Ctrl-C finishes the current run and stops |
| `make integrity` | Check that the evidence and provenance records are intact (21 checks, read-only; needs `make migrate`). Exit code 0: every check ran and found nothing; 1: a violation; 2: something could not be checked, for example a database that is not fully migrated |
| `make synthetic` | Generate a small demo batch of invented subjects and documents (seed 1, 3 subjects of 4 documents; safe to repeat; needs `make migrate`). More: `cd backend && uv run python -m medatlas synthetic generate --help` |
| `make eval-synthetic` | Run the two checked-in generated datasets (clean and noisy) through the pipeline with a perfect reader of their answer key: it shows the key and the pipeline agree, and measures no model (needs `make migrate`) |
| `make eval` | Run the smoke evaluation over recorded answers and print its scores (needs `make migrate`; no worker, no model) |
| `make eval-retrieval` | Score keyword search on the queries the two checked-in generated datasets' answer keys give: it makes their evaluation batches, parses and chunks them, and prints recall@1, @5, @10 and MRR (an exact-keyword baseline over invented text; keyword search only, with no embedding and no model; run by hand, `python -m medatlas eval retrieval --golden-file <file> --methods keyword,semantic,hybrid` also embeds the chunks with the fake, test-only embedder, under the same rules, and asks those methods too, in the words form, and adding `--comparison backend/fixtures/evaluation/m12-comparison-queries-v1.json` also sets the three against chance on the frozen comparison set (diagnostics, see `docs/EVALUATION.md`); needs `make migrate`; it writes, so it refuses unless `MEDATLAS_DATABASE_URL` names a `medatlas_eval_*` database, `MEDATLAS_CONFIRM_WRITE_TO_DATABASE` is exactly that name, and `MEDATLAS_STORAGE_DIR` is an absolute path inside the temporary directory; `medatlas`, `medatlas_m11_run`, and PostgreSQL's own databases are never accepted) |
| `make eval-extraction` | Score fact extraction (conditions, observations, medication statements, procedures, events, and their time) on the golden notes over recorded answers (needs `make migrate`); with `MEDATLAS_AI_PROVIDER=anthropic` it scores a live model |
| `make eval-mapping` | Score how well wordings are matched to concepts on the golden wordings over recorded replies (needs `make migrate`; it loads the terminology files first); with `MEDATLAS_AI_PROVIDER=anthropic` it scores a live model |
| `make api-spec` | Regenerate `openapi/openapi.json` and the web API types after changing the API |
| `make db-psql` | Open `psql` on the development database |

Each target wraps a plain tool you can run yourself: `uv run pytest`, `uv run ruff check .`,
`pnpm test`, `pnpm lint`, and so on, from `backend/` or `web/`.

## Configuration

All configuration is through environment variables (see [`.env.example`](.env.example)). The backend
refuses to start with a clear message if `MEDATLAS_DATABASE_URL` is missing or invalid. The web dev
server proxies `/api` to the API, so no CORS setup is needed in development. `MEDATLAS_STORAGE_DIR` and
`MEDATLAS_MAX_UPLOAD_BYTES` control where uploaded documents are kept and how large they may be.
`MEDATLAS_AI_PAYLOAD_RETENTION_DAYS` (unset by default) is how long `ai purge` keeps the raw output of AI calls.

## Working on the project

- One milestone at a time, in the order in [`docs/ROADMAP.md`](docs/ROADMAP.md). Do not build ahead.
- Change the API by editing the backend, then run `make api-spec` and commit the regenerated
  `openapi/openapi.json` and `web/src/core/api/schema.d.ts`. CI fails if they drift.
- Add a database change as a new numbered SQL file in `backend/migrations/`. Never edit a migration that
  has been applied anywhere.
- Never put real patient data anywhere in the repository, including tests, fixtures, and logs. Everything
  in `backend/fixtures/synthetic/` is invented, and the app asks for synthetic documents only.
