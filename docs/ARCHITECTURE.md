# MedAtlas: Architecture

Technical architecture for MedAtlas. Product intent is in [`PROJECT.md`](PROJECT.md); the conceptual
data model is in [`DATA-MODEL.md`](DATA-MODEL.md); AI design is in [`AI-ARCHITECTURE.md`](AI-ARCHITECTURE.md);
engineering rules are in [`/AGENTS.md`](../AGENTS.md).

**Status:** a design that is implemented one milestone at a time. M1 (foundation), M2 (document
ingestion), M3 (parsing and processing runs), M4 (the AI foundation and evaluation harness), M5a (condition extraction),
M5b (observations, medication statements, and their time), M6 (human verification), M7 (terminology and normalization), and M8 (procedures, events, and the timeline) are implemented; everything else described here is still a plan. What exists is in
[`milestones/`](milestones/). Modules, tables, and endpoints are created **only at the milestone that needs
them** (AGENTS.md §3). Where this document names a technology as a "default", it is a proposal that must be
confirmed by an ADR before use.

---

## 1. Architectural Principles

1. **Modular monolith.** One backend codebase, one deployable, internally split into domain modules.
   No microservices, no message broker, no service mesh. Split only when a concrete problem demands it.
2. **Explicit over clever.** Plain control flow, plain SQL, no hidden framework behavior. A developer
   can trace a request from route to SQL by reading code.
3. **PostgreSQL is the system of record** for relational data, job state, and (initially) search.
   Add other stores only when Postgres demonstrably cannot do the job (ADR required).
4. **Provenance is structural, not optional.** Every fact, run, and AI call is attributable. Provenance
   is enforced by foreign keys and constraints, not by convention.
5. **AI is a replaceable, untrusted component** behind a narrow interface. Deterministic code decides
   what is stored, trusted, and shown (see `AI-ARCHITECTURE.md` §2).
6. **Immutable sources, append-mostly facts.** Documents are never modified; facts are revised, not
   overwritten.
7. **Synthetic data only** in every environment this repository defines.

---

## 2. System Overview

```text
                 ┌────────────────────────────┐
                 │  Browser: web/ (TypeScript) │
                 └──────────────┬─────────────┘
                                │ HTTPS, JSON (REST, /api/v1)
                 ┌──────────────▼─────────────┐
                 │  Backend API process        │   controllers -> services -> repos
                 │  (domain modules)           │
                 └───┬─────────────────────┬──┘
                     │ SQL                 │ file read/write
         ┌───────────▼──────────┐   ┌──────▼───────────────┐
         │  PostgreSQL          │   │  Document storage    │
         │  (data, jobs, search)│   │  (immutable blobs)   │
         └───────────▲──────────┘   └──────▲───────────────┘
                     │ SQL                 │
                 ┌───┴─────────────────────┴──┐        ┌───────────────────────┐
                 │  Worker process             │ ─────▶ │  AI model provider(s) │
                 │  (same codebase as API)     │ client │  (external, replaceable)│
                 └─────────────────────────────┘        └───────────────────────┘
```

Deployable units:

| Unit | Purpose |
|---|---|
| **Web app** | Single-page TypeScript application. Talks only to the API. |
| **Backend API** | Serves HTTP. Short, synchronous work only. Enqueues long work. |
| **Worker** | Runs the same codebase in a different entry point. Executes processing jobs (parsing, extraction, embedding, evaluation). |
| **PostgreSQL** | Relational data, the job queue, full-text search, and (if approved by ADR) vector search. |
| **Document storage** | Immutable original files, addressed by content hash. Local filesystem, with all file access in one place inside the `document` module. No storage interface until a second backend (e.g., object storage) actually exists. |

The API and worker share modules and the database. They never call each other over the network; the
job queue is the only channel between them. The queue is the `processing_run` table (DATA-MODEL §3.14):
a queued run is a job, so one record serves as both work item and audit trail.

---

## 3. Backend Architecture

### 3.1 Module structure

Per AGENTS.md §4, each domain module generally contains:

```text
<module>/
├── type/         domain models, requests, responses, enums, value objects, filters
├── repo/         SQL and persistence only
├── service/      business logic, workflows, transactions
└── controller/   HTTP boundary, thin
```

Omit layers a module does not need. One addition this document proposes, for modules that call
external systems (AI providers, file storage):

```text
└── client/       adapters for external systems; implement an interface defined by the owning service
```

`client/` is a refinement of AGENTS.md, not a conflict with it. It keeps outbound I/O separate from
`repo/` (which is database-only). It exists since M2, where `document/client/blob_store.py` is the one
place document bytes are read and written (ADR-0012), and in `ai/client/` since M4, where the offline providers live.
No service imports a `client`; the entry point and tests choose the adapter and hand it in.

### 3.2 Candidate modules

Created one at a time, when a milestone needs them. The backend is Python with FastAPI (ADR-0006); each
module is a package `backend/src/medatlas/<module>/` with the `type/ repo/ service/ controller/` layers.
`health` (M1) is an operational module that exists to establish this layout.

| Module | Owns | Notes |
|---|---|---|
| `user` | Users/reviewers, later roles and audit events | Minimal local user at first; extended by the access-control milestone. **Not created yet:** M2 seeds the one local `app_user` row in a migration and resolves the actor in `platform/actor.py`; the module appears when it has code. |
| `health` | Health/readiness report (database reachable, migrations applied) | Operational, not a domain module; the reference example of the layer layout. |
| `subject` | Synthetic subjects | Small. Identity rules in DATA-MODEL. Implemented in M2. |
| `document` | Documents, subject-assignment history, versions, stored blobs, parsed segments and source locations | Includes the deterministic parse stage. M2 implemented documents, assignment history, versions, and blob storage; M3 added the parsers, segments, and the parse endpoints ([`PARSING.md`](PARSING.md)); M5b added the optional document date a person records when uploading a version (the only anchor for relative times). |
| `processing` | Processing runs, job queue, worker loop, stage orchestration | Generic; knows nothing about medicine or documents. **Implemented in M3** ([ADR-0013](adr/0013-processing-runs-and-the-worker.md)): the run and its lifecycle, the claim, bounded retry, and the worker loop. It is handed a handler per stage by the entry point; a test checks that it imports only `platform`. |
| `ai` | Model-provider interface, prompt registry, AI invocation records, structured-output helpers | The only module that talks to model providers. **Implemented in M4** ([ADR-0014](adr/0014-ai-provider-interface-and-invocation-recording.md)): `type/ client/ repo/ service/`, no controller (nothing in the API calls a model), depends only on `platform` (a test enforces it). Only the offline fake and replay providers exist; no real provider is chosen. |
| `extraction` | Extraction pipelines that turn segments into fact proposals; the `normalize` stage (M7) | Calls `ai`, validates, hands to `fact`. **Implemented in M5a** ([`EXTRACTION.md`](EXTRACTION.md)) for conditions and **extended in M5b** ([ADR-0017](adr/0017-temporal-context-document-date-and-new-fact-types.md), accepted 2026-10-15) to observations, medication statements, and their time: the combined prompt `extract_facts`, input selection, quote location, per-proposal validation, the deterministic temporal resolver, the two-phase `extract` stage, the golden evaluation, and `POST .../versions/{id}/extract` (see section 4). It imports no `subject` code (a test checks the allowed modules), so it names the three date precisions itself. **Extended in M8** ([ADR-0021](adr/0021-procedure-event-and-the-timeline.md), accepted 2026-10-22): the prompt is `extract_facts` v2 and the component version "2", the reply has five lists, and procedures and events are validated and recorded like the other kinds. **The `normalize` stage lives here too (M7)**: it reads a version's wordings from `fact`, matches them through `terminology`, asks a model about what is left with a prompt authored here (`suggest_concepts`), validates the answer against the list the model was shown, and hands the mappings to `terminology`; `POST .../versions/{id}/normalize` is its endpoint. |
| `fact` | Facts, revisions, evidence links, assertions, temporal context | Central domain module. **Extended in M8** to procedures and events (`fact_procedure`, `fact_event`, and `fact_temporal` for four kinds; migration 0017) and with the chronological read the timeline asks for. **Implemented in M5a for condition facts** ([ADR-0015](adr/0015-fact-storage-and-extraction-idempotency.md)) and **extended in M5b** to observations and medication statements with their time (`fact_observation`, `fact_medication_statement`, `fact_temporal`; ADR-0017, accepted 2026-10-15): the read endpoints (a fact is one of three kinds, told apart by its type), the check `document` asks before a reassignment. **Extended in M6** ([ADR-0018](adr/0018-human-verification-decisions-and-corrections.md), accepted 2026-10-20): it holds the steps a decision asks of it (lock the fact, write a reviewer's revision, move the fact onto the decision just recorded), the review queries, and the revision history. It has no endpoint that changes a fact: a fact is changed only by a decision, through `verification`. |
| `terminology` | Terminology systems, concepts, their terms, mappings | **Implemented in M7** ([ADR-0020](adr/0020-terminology-and-normalization.md), accepted for D1 to D4 and only what they need, the rest `Proposed`, some built mechanisms among it; [`TERMINOLOGY.md`](TERMINOLOGY.md)): `type/ repo/ service/ controller/`. It loads coding systems from files (the loader is idempotent and append-only), compares a wording with their terms, stores and reads mappings, serves the lookup and the version's mappings, converts a unit's number on reading, and gives the `verification` service the two steps a decision about a mapping asks of it. It calls no model and imports only `platform` and the fact *types* (a test checks both). Its reads of mappings join the fact and document tables read-only, documented in the repo. |
| `verification` | Review queue, verification decisions | Writes decisions; changes fact state via `fact` service. **Implemented in M6** ([ADR-0018](adr/0018-human-verification-decisions-and-corrections.md), accepted 2026-10-20): `type/ repo/ service/ controller/`. The service decides what is allowed (the move table, the reason rule, the expected decision number) and records the decision and the fact's new state in one transaction; the database refuses every combination the code gets wrong (migration 0015). The review list is served from `fact`'s queries, not a second copy of them. It depends only on `fact` and `platform`, plus the name of a document type in a response type (a test checks this); no module depends on it. **Extended in M7**: a decision may be about a mapping, through `terminology` (the same moves without `correct`, `mapping_decision_service`), so it also depends on `terminology`. Also `feedback_service`, behind `python -m medatlas review export`. |
| `search` | Text chunks, keyword index, embeddings, retrieval | **Implemented in M11** ([ADR-0024](adr/0024-keyword-search-and-text-chunks.md), accepted 2026-10-24): `type/ repo/ service/ controller/`. The chunker is pure; the `chunk` stage splits a parse's segments into `text_chunk` rows (the module's one table, and the only one it writes; a test checks that), and `search_service` finds the passages of a subject's prepared versions and the facts whose current words contain the words asked for, through PostgreSQL's built-in full-text search (the `simple` configuration). Its queries read `segment`, `document_version`, `document`, `processing_run`, `fact`, and the typed fact tables read-only, as section 3.3 allows a clearly named read-only query to do, and facts are assembled by the `fact` service. It depends only on `document`, `fact`, `subject`, `processing`, and `platform` (a test checks the set), calls no model, and **no module but `evaluation` depends on it** (a test checks that). **Search by meaning (M12, S4; [ADR-0025](adr/0025-semantic-and-hybrid-retrieval.md), accepted in part 2026-11-02):** `semantic_service` follows the steps of D9 (the phrase, the date range, `operator_rule`, the subject, the word check, `phrase_embedding` outside any transaction, then one consistent read), `semantic_rank` checks every stored vector and orders by the rounded cosine, and `semantic_search_repo` scans the embedded passages of the subject through a named server-side cursor (`SCAN_BATCH_SIZE`) in a transaction whose first statement is `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY` (P-17 = M2); the embeddings are written by the `embed` stage (S3). Keyword search is untouched. **Search by both methods (M12, S5):** `hybrid_service` follows the same steps up to the embedding and then reads in **one** such snapshot: after `SET TRANSACTION` (its first statement) it checks again that the phrase has a positive term (S5 decision D-06), runs the keyword half (`passage_search_repo.search`, the same query and order as keyword mode, with its limit set to the fusion depth, 100, and with `d.created_at` and `v.content_hash` added to what it returns, D-05), runs the semantic scan, and hands the two ordered lists to `fusion.fuse`, a pure function that adds `1 / (60 + rank)` for each list that placed a passage with exact fractions (P-10 and P-11, frozen implementation parameters, not part of the API) and orders by that sum, then by the keys of ADR-0024 D5 as amended. Only then does it fetch the fields of the passages that only meaning placed, mark the words of those the keyword method placed, and count the coverage and the facts. The consistent-read boundary is that one transaction; the phrase is embedded before it, never inside one. **For the retrieval evaluation (M12, S6):** `semantic_multi_repo` and `multi_subject_search` are the one-subject scan, coverage, semantic search, and hybrid search with their subject test applied to a list of subjects (the SQL fragments of `semantic_search_repo` are rewritten, not copied, and a test compares the whole statements), they return passages only, and nothing but `evaluation` imports them (a boundary test checks that, so they are unreachable from the API, ADR-0025 D9). `eval retrieval` keeps keyword search as its default; `--methods semantic` or `hybrid` also embeds the chunks, with the fake embedder only, after the write guard has passed. The coverage check and each search read in transactions of their own, so a run is not one snapshot: it is made on an isolated evaluation database that no one else writes to, which the operator guarantees (`docs/EVALUATION.md`, *Run conditions*). |
| `research` | Grounded question answering, AI interpretations | Consumes `search`, `ai`, `fact`. |
| `timeline` | Read-side assembly of facts over time | **Implemented in M8** ([ADR-0021](adr/0021-procedure-event-and-the-timeline.md), accepted 2026-10-22): `type/ service/ controller/`, no table and no repo. The service says where each fact sits (dated, or undated with one of three reasons) and applies the filters; the one ordering query is `fact_repo.list_chronologically`. It depends only on `fact` and `subject` (a test checks it) and no module depends on it. |
| `provenance` | Read-side assembly of a fact's provenance, and the integrity checks | **Implemented in M9** ([ADR-0022](adr/0022-provenance-explorer-and-integrity-checks.md), **Accepted**): `type/ repo/ service/ controller/`, no table and no migration. The provenance service assembles the chain of a fact (document version, decisions, revisions, evidence, the extraction runs and the recorded model calls given the cited passage, and their prompt) through the services of `fact`, `document`, `processing`, `ai`, and `verification`; it says which calls were given a passage and never which produced the fact, and it returns no model input or output. The integrity checker is 21 read-only SQL checks in four families (quote, references, completeness, state), run in one `REPEATABLE READ` read-only snapshot with a statement timeout; the SQL is in `provenance/repo` as the clearly named read-only query ARCHITECTURE 3.3 allows over other modules' tables. A check that cannot run is `not_run`, never a pass, and a schema that is not fully migrated is refused (503 `schema_out_of_date`; CLI exit code 2). It depends on the five modules above and `platform`, and no module depends on it. |
| `evaluation` | Datasets, cases, runs, metrics | Isolated from production fact tables. **Implemented in M4, minimally** ([`EVALUATION.md`](EVALUATION.md)): the toy dataset, the non-medical smoke task, the runner, and two form-validity scores, run by `make eval`. No answer key, API, or screen yet. |
| `synthetic` | Synthetic subject/document generation | M2 added `synthetic_batch` and the loader for hand-authored fixtures (`make seed`). **Implemented in M10** ([ADR-0023](adr/0023-synthetic-data-generator-and-evaluation-subjects.md), Accepted): `type/ repo/ service/ controller/`. The generator (`generator.py`, with `rng.py`, `vocabulary.py`, `history.py`, `times.py`, `documents.py`) is pure and deterministic: parameters in, subjects, documents, and a golden-file answer key out. `batch_service` loads a batch through the ordinary `subject` and `document` services, one subject and its documents per transaction, and the controller offers `POST` and `GET /synthetic/batches`. It owns `synthetic_batch` (extended by migration 0018) and **no table for the key**: the key is a file. It imports `subject`, `document`, `platform`, and the *types* of the golden file from `extraction` (a test checks the set, and that no module imports `synthetic`). |
| `interop` | Import/export mappings (e.g., FHIR) | |
| `platform` | Non-domain infrastructure: configuration, DB connection/transactions, HTTP setup, logging, error types, job-queue primitives | Not a domain module; contains no business rules. |

### 3.3 Dependency rules

- `controller` → `service` → `repo`. Controllers never touch repos; services never touch HTTP types.
- A service may call **another module's service**. It must **not** call another module's `repo` or write
  to another module's tables. (Cross-module reads for reporting go through the owning service, or a
  clearly named read-only query in the consuming module, documented as such.)
- Types may be imported across modules. Types hold no I/O.
- Expected direction (an arrow means "may call the service of"):
  - `extraction` → `ai`, `document`, `fact`, `terminology` (M7 built the last; a test checks the set)
  - `verification` → `fact` and `terminology` (checked by a test, which also checks that no module imports `verification` but `provenance`, and only in the three files that assemble a fact's view)
  - `search` → `document`, `fact`, `subject`, `processing` (M11), and `ai` (M12: the embedding contract and the checks of a reply; the embedder itself is chosen by `app.py` and `__main__.py`, since no service may import `ai/client`). A test checks the set, and that no module but `evaluation` imports `search`.
  - `research` → `search`, `ai`, `fact`
  - `timeline` → `fact`, `subject` (M8; a test checks the set, and that no module imports `timeline`)
  - `provenance` → `fact`, `document`, `processing`, `ai`, `verification` (M9; a test checks the set, and that no module imports `provenance`)
  - `synthetic` → `subject`, `document`, and the golden-file *types* of `extraction` (M10; a test checks the set, and that no module imports `synthetic`; `extraction` imports neither `synthetic` nor `evaluation`)
  - `evaluation` → `extraction`, `research`, `search` (runs them; never writes production fact views). M11's retrieval evaluation is the first use of `search` (it makes a batch's evaluation subjects searchable by parsing and chunking them, then runs the key's queries through `search`; a test checks the set it imports).
  - `fact`, `document`, `terminology`, `subject`, `user` depend only on `platform` (and on each other's
    types and ids; `terminology` takes the names of a fact's mappable fields from the `fact` types, and a test limits it to that). **One exception, added in M5a:** `document`'s assignment service asks `fact` whether any
    fact cites a document before it may be reassigned (ADR-0005). `fact` imports nothing from `document`, so
    there is no cycle, and a test limits the exception to that one file.
  - `ai` depends only on `platform`
  - `extraction` depends only on `ai`, `document`, `fact`, `processing`, and `platform` (checked by a test); `document` does not depend on `extraction`
  - `processing` is called by the others to enqueue/track runs and depends only on `platform`

  Cycles between modules are a design error: extract the shared concept or move the workflow up.
- `ai` does not know about facts or medicine. `extraction` and `research` give it prompts and schemas.
- Transactions are opened in services, never in controllers or repos. A workflow spanning modules runs
  in one transaction opened by the calling service. **A model call is never made while a transaction is open**
  (ADR-0014): the `ai` helper records each call in a transaction of its own, after the call returns, and refuses to make a call while one is open (`platform/db.py`, ADR-0013 amendment).
- **Table ownership:** every table has one owning module; see DATA-MODEL "Table ownership". Cross-module
  foreign keys are allowed; cross-module repo access is not.
- **Prompts and output schemas are authored in the domain module that uses them** (e.g., `extraction`)
  and registered with `ai`, which versions and records them. `ai` never contains medical wording.
- **Actor:** the current user is resolved in one place in `platform` (a request context) and passed to
  services. Initially it always yields the local user; the access-control milestone changes only how it
  is resolved.

### 3.4 Persistence conventions

- Plain SQL (or a thin query builder) in `repo/`. No ORM-generated schema; migrations are the source of
  truth. Queries are readable and individually inspectable.
- Versioned, forward-only migrations, applied from empty in CI (AGENTS.md §5). **One linear migration
  history for the whole database** (not per module); each migration states its owning module(s) in
  its name or header comment. Tool choice by ADR in M1.
- Primary keys: opaque identifiers (e.g., UUIDs). Timestamps stored in UTC with time zone.
- Constraints (FKs, checks, uniqueness, not-null) express domain rules; see DATA-MODEL.
- JSONB only for raw AI output, raw provider data, and flexible metadata.

---

## 4. API Architecture

- **Style:** REST over HTTPS, JSON bodies, resource-oriented, prefix `/api/v1`.
- **Contract:** an OpenAPI description is the contract between backend and web. Frontend types are
  generated from, or checked against, it. Contract tests keep them aligned.
- **Controllers are thin:** parse and validate the request shape, check authorization (when introduced),
  call one service method, map the result to a response type.
- **Errors:** one consistent error shape (RFC 9457 problem details style): stable machine-readable
  `code`, human message, optional field errors. Errors never contain document text or medical content.
- **Pagination:** cursor-based for lists that can grow (documents, facts, runs). Filtering via query
  parameters, defined as filter types in `type/`.
- **Long-running work is asynchronous.** Starting extraction, embedding, or evaluation returns `202`
  plus a `processing_run` resource the client can poll. The API never blocks on a model call. Parsing
  (M3) already works this way: `POST .../versions/{id}/parse` queues a run and answers `202`; the worker does
  the parsing; the client polls `GET /processing-runs`. Asking again while a run is queued, running, or done
  for the same parser returns that run (`202` while unfinished, `200` once it has succeeded).
- **Facts (M5a, M5b, M8):** `GET /documents/{d}/versions/{v}/facts` (paged, in extraction order, optionally limited to one
  `fact_type`) and `GET /facts/{id}` serve facts with origin, verification state, certainty, assertion attributes, the
  producing run, and evidence quotes. **Since M8 a fact is one of five kinds**: a `procedure` (`procedure_text`) and an `event` (`event_text`) join the three below and, like an observation and a medication statement, carry a `temporal` object. A fact is a union discriminated by `fact_type`: a **condition's JSON is exactly what
  it was in M5a**; an **observation** and a **medication statement** add their typed content and a `temporal` object (the
  time, how it was obtained, the original words and their evidence, the resolved bounds and precision as
  `{value, precision}` dates, and the anchor used). Evidence has a role, `supports` or `context` (where a time is stated).
  They are read-only (a fact is changed only by a decision, below), and answer `Cache-Control: private, no-store` because quotes are document content. **Since M6** the list leaves out rejected facts unless `include_rejected=true`, and a fact carries its `revision_number`. A fact does **not** carry the number of its latest decision: that is on the review item (below), so a condition's JSON is still what ADR-0017 accepted. `POST .../versions/{v}/extract` queues
  an extraction (`202`, or `200` for one already done) and is refused with `subject_required`, `parse_required`, or
  `provider_not_configured`.
- **Synthetic batches and the purpose of a list (M10, ADR-0023):** `POST /synthetic/batches` (`{seed, subjects, documents_per_subject, noise_level, purpose}`) makes a batch of invented subjects and documents synchronously, **at most 25 subjects of at most 8 documents** (the command line may ask for more), and answers `201`; the same request again answers `200` and adds nothing (a batch that stopped part-way is finished). `GET /synthetic/batches` and `GET /synthetic/batches/{id}` return a batch with its generator, version, seed, parameters, the hash of its answer key, and how many subjects and documents exist (`complete` is false while a load is unfinished). Nothing carries a document's words. `GET /subjects`, `GET /documents`, `GET /review/facts`, and `GET /review/mappings` take `purpose` (`research`, the default, `evaluation`, or `all`), and `GET /subjects` takes `synthetic_batch_id`; a request that names a subject or a batch is not filtered. Attaching a document to an evaluation subject, or moving one from it, is refused with `409 evaluation_subject`, and adding a version to a document of an evaluation subject is refused with `409 evaluation_document_immutable` whatever the bytes (`POST /documents/{id}/versions`; the generator writes the first version through another function). There is no role before M19, so the bound on the request is the only protection.
- **Provenance and data health (M9, ADR-0022):** `GET /facts/{id}/provenance` returns the fact (as the fact endpoints do), its document version with the hash of its bytes, its decisions and revisions, and every extraction run that found evidence for it with its prompt (name and version), its model, the parse it read, and the recorded calls that were given a passage the fact cites. `GET /integrity?limit=` runs every integrity check over the whole database in one read-only snapshot and returns, for each, the rows examined, the violations (the whole count, with at most `limit` listed as a kind of record and an id), and a status of `passed`, `failed`, or `not_run`; it holds no text, and is refused with `503 schema_out_of_date` when a migration is not applied. Both are read-only, synchronous, and `Cache-Control: private, no-store`. `python -m medatlas integrity check` (`make integrity`) prints the same report and exits 0, 1, or 2.
- **Search (M11, ADR-0024, accepted 2026-10-24):** `POST /documents/{d}/versions/{v}/chunk` prepares a parsed version for search: it queues a `chunk` run and answers `202` (or `200` once the same chunking has succeeded) and is refused with `409 subject_required`
  or `409 parse_required`; the worker does the chunking and the client polls `GET /processing-runs?stage=chunk`. `GET /subjects/{subject_id}/search?q=` searches one subject (a research or an evaluation subject, whichever is named; there is no `purpose`
  parameter and no search across subjects). It takes `q` (1 to 200 characters; words, `"a phrase"`, `or`, `-excluded`; at least one positive term, else `422 invalid_query`), `document_type` (repeatable), `verification_state` (repeatable; the
  default is `unverified`, `verified`, and `corrected`), `date_from` and `date_to` (a version or fact with no date is never removed), and `limit` (default 20, at most 100). It answers two lists that are never merged,
  `passages` (a piece of a document's own text, with its segment, offsets, version, and highlight ranges) and `facts` (each exactly as the fact endpoints return it, with the fields that matched), each with `total` and `truncated`, a `method`
  (`keyword`), a `score`, and the words that matched. It is read-only, synchronous, and `Cache-Control: private, no-store`; a phrase is never logged or repeated in an error. A subject that does not exist is `404 subject_not_found`.
  Reassigning a document whose version has been prepared is refused with `409 document_has_chunks`.
  **Search by meaning (M12, S4) and by both methods (S5):** `mode` is `keyword` (the default; the response is what M11 gave), `semantic`, or `hybrid`; any other value is `422 validation_error`. `mode=semantic` ranks the subject's embedded passages (latest chunk run of each version, embeddings of the one configured model from succeeded embed runs) by the rounded cosine of the fake embedder's vectors; a passage hit has `method` `semantic`, a `score` that is a similarity, and no highlights or matched terms, and `passages` also carries `coverage` (`embedded`, `not_embedded`), `embedder` (`provider`, `model`), and `test_only`, none of which keyword mode emits. `passages.total` is the number of embedded passages in scope (there is no threshold). The facts list is the keyword list in every mode and a fact hit is always `keyword`. The refusals: `422 operators_not_supported` (a quotation mark, `or`, or a minus before a letter; before the subject and the embedder), `422 phrase_not_embeddable` (the phrase's vector is all zero), `503 embedder_unavailable` (the call failed or the reply failed any other check, the norm band of P-14 included), and the generic `500` for a stored vector that fails the length or norm check. The database phase is one `READ ONLY`, `REPEATABLE READ` snapshot. A phrase and its vector are never logged or repeated in an error. **`mode=hybrid`** fuses the keyword list (the same words and order as keyword mode) and the semantic list over the first 100 of each, by reciprocal rank fusion (S5 decisions D-01 to D-08). Every hit has `method` `hybrid`, a `score` that is the exact fused sum converted once to the nearest double (equal scores are exact ties, and the order is by the exact sum, then the keys of ADR-0024 D5), and `contributions`: a list, keyword first, with an entry `{method, rank, score}` for each method that placed the passage, where `rank` is the 1-based position in that method's own order and `score` is that method's own score (`ts_rank_cd` or the similarity). A hit that the keyword method placed has `highlights` and `matched_terms`; a hit that only meaning placed has **neither key** (omitted, not empty lists), which is why the contract has two hit types for this mode. `passages` has `coverage`, `embedder`, and `test_only` as in semantic mode, and `passages.total` is the number of distinct passages that either list placed within its depth (at most 200), not the number of keyword matches. The answer stays a hybrid answer when one list is empty (nothing embedded, or no match): the coverage and the contributions say what each method placed. The refusals and their order are those of semantic mode, and the facts list is the keyword list.
- **Verification (M6, ADR-0018):** `POST /facts/{id}/decisions` records one human decision (`verify`, `correct`, `reject`, or
  `reopen`) and returns it with the fact as it now is (`201`). The body carries `expected_decision_number` (the review item's
  `decision_number` as the reviewer saw it): a fact decided since is refused with `409 decision_conflict`, a move the state does not
  allow with `409 invalid_transition`, and the same request sent again after it succeeded is answered `200` with the decision it
  made. A `correct` and a `reject` need a `reason` (`422 decision_reason_required`); a `correct` carries the whole content of the
  new revision (the evidence and the time do not change). `GET /facts/{id}/history` returns every decision and every revision,
  oldest first; `GET /review/facts` lists the facts in one state (the `unverified` list is the review queue: facts the document
  is unsure of, or whose time could not be placed, come first, each item saying why in `reasons`, then the rest, in extraction
  order) with a keyset cursor; `GET /review/facts/{id}` returns one fact in any state with its document, **the number of its latest decision
  (`decision_number`, or null if nobody has decided it; a required, nullable member)**, and **the prompt its producing run gave the model
  (`prompt`: name and version only, never the prompt's text, hash, or any model input or output)**. Both are on the review item
  and neither is on a fact, so a fact's own JSON is not changed by them (ADR-0018, D1 and D2, accepted 2026-10-20; ADR-0017's promise
  about a condition's JSON stands).
  Every response that carries a reviewer's words is `private, no-store`, and a reviewer's words never appear in an error or a log.
- **Terminology and mappings (M7, ADR-0020):** `GET /terminology/systems` lists the loaded coding systems (kind, licence note, size) and
  `GET /terminology/concepts` looks concepts up by code, name, or synonym (paged). `POST .../versions/{v}/normalize` queues a
  `normalize` run (`202`, or `200` for one already done) and is refused with `terminology_not_loaded`, `subject_required`, or
  `facts_required` (`409`), or `provider_not_configured` (`503`). `GET .../versions/{v}/mappings` lists a version's mappings in fact
  order, each with the fact's own wording (`source_text`), the concept and its system, the method, the state, the run, and, for a unit
  mapping that converts, `quantity` (computed on reading, never stored, with the `source_value` and `source_unit` it was computed from, and
  absent for a mapping a reviewer rejected), and `current_revision_number` (the fact's newest revision, so an earlier-revision mapping can be told
  from a current one); rejected mappings and those of rejected facts are left out
  unless `include_rejected`. `GET /facts/{id}/mappings` lists a fact's mappings across revisions. `GET /review/mappings` (the
  `unverified` list is the mapping review queue: a model's suggestions first, then synonym matches, then exact matches) and `GET
  /review/mappings/{id}` (with the fact and its evidence, **the number of the latest decision**, and for a model's suggestion the prompt's
  name and version) serve the review; `POST /mappings/{id}/decisions` (`verify`, `reject`, `reopen`, with `expected_decision_number`, the
  same conflict and repeat rules as a fact's) and `GET /mappings/{id}/history` record and show decisions. **No fact schema changed**,
  and a mapping, like a fact, carries no decision number: that is on the review item only. Responses that carry a wording are
  `private, no-store`.
- **Timeline (M8, ADR-0021):** `GET /subjects/{id}/timeline` returns a subject's facts, each exactly as the facts endpoints return it, with its
  `placement` (`dated`, or `undated` with the reason `not_stated`, `unresolved`, or `not_read`) and the document it was found in: dated facts first in
  the order of the start of their period, then undated ones in extraction order. Query: `fact_type` and `verification_state` (each repeatable; the
  default view leaves out `rejected`), `date_from` and `date_to` (a dated fact whose stated period overlaps the range is kept, a missing bound being
  open, so a period with no stated end is treated as continuing after its start because the document does not say it ended; an undated fact is never removed by a range), and `limit` (default and maximum 500). The answer has `total` and `truncated`; there is no cursor.
  `404 subject_not_found`, `422 invalid_date_range`. `private, no-store`. There is no origin filter (one origin exists).
- **Document date (M5b):** the upload endpoints (`POST /documents` and `POST /documents/{d}/versions`) take an optional
  `document_date` and `document_date_precision`; versions return it as a `{value, precision}` date or `null`. It is the
  date a person records, never verified and never inferred, and a version keeps the date it was inserted with.
- **Idempotency:** document upload is idempotent by content hash within a document (same bytes for the
  same document yield the existing version, not a duplicate; the API answers `200` instead of `201`).
  Identical bytes uploaded as a *new* document create a new document, because re-ingesting under the
  correct subject is the remedy for a wrong assignment (ADR-0005, decided in M2).
- **Resource ownership:** each module's controller owns the resource paths of its own entities, and
  nested paths belong to the module that owns the child (e.g., facts of a subject are served by the
  `fact` controller). Endpoints that start pipeline stages live in the module whose entity is acted on
  (e.g., "parse this version" is in `document`; "extract this version" is in `extraction`, because extraction calls the
  document services and a document endpoint that called extraction would make the two depend on each other. Its path is
  still the version's) and call `processing` through its service; generic
  run status (`/processing-runs`) is served by `processing`.
- **Wire formats:** instants are ISO 8601 in UTC; clinical dates are `{value, precision}` objects;
  quantities are `{value, unit}`. The API never returns pre-formatted dates, numbers, or localized
  strings: formatting is the frontend's job (`web/core`).
- **Internal-only data:** response types never expose storage paths or raw model input/output. No
  endpoint exposes raw model output before the access-control milestone; afterwards, only a dedicated,
  role-protected, audited endpoint. **One exception (M9, ADR-0022, approved by the project owner 2026-10-22):** the provenance of a fact
  may show a *record* of a model call that was given a passage the fact quotes (its outcome, reason codes, token counts, latency, time, and whether its
  payload is kept, cleared, or never kept), never a payload, an input, a hash, the ids the call was given, or a prompt's text. A contract test names the
  only two field names that carry the words `payload` or `invocation` and the one schema they may appear in.
- **Provenance in every response:** any representation of a fact includes origin, verification state,
  certainty, and links to evidence. The API cannot return a fact stripped of its state.
- **Authentication/authorization:** deferred (single-organization, local first). The controller layer is
  where it will attach; a reviewer identity is still recorded on every verification decision from the
  start (a local development user is acceptable).
- **Versioning:** breaking changes require a new version prefix. Additive changes do not.

---

## 5. Frontend Architecture

Per AGENTS.md §6:

In the repository this tree lives under `web/src/` (ADR-0009).

```text
web/
├── core/         API client, routing, i18n, formatting (dates/numbers/units), error handling,
│                 theming, accessibility helpers, shared hooks/utilities
├── components/   reusable, domain-agnostic UI: layout, tables, forms, dialogs, charts, empty/loading/
│                 error states, confidence and status indicators
├── modules/      one folder per product capability, each owning its API calls, state, and
│                 feature components. Modules follow **product capabilities**, not backend
│                 modules one-to-one (candidates: documents, facts, verification, timeline,
│                 search, research, evaluation); a screen may combine several API resources.
└── pages/        route-level entry points that compose modules and components; no business logic
```

Rules:

- `pages` → `modules` → `components` → `core`. A lower layer never imports a higher one. Modules do not
  import each other's internals; shared behavior moves down to `components` or `core`.
- **Provenance UI is a shared component family** (in `components/`), reused everywhere a fact appears:
  origin badge, verification state, certainty indicator, "view source passage". Consistency here is a
  safety property. Since M6 the display of a fact itself (its statement, the source passage with the cited words marked, the
  time, and how it was found) is in `components/fact/`, because two modules show facts (`facts` for a version, `verification`
  for review) and modules do not import each other; the verification state badge is one of the four states, each with its own
  icon and word.
- **Terminology screens (M7)** are one module, `web/modules/terminology`: the matching panel and the version's mappings (composed on the
  version page beside the facts), the mapping review workspace, and the concept lookup. It does not import the `facts` or
  `verification` modules; it shows the fact through the shared `components/fact/` display, and it has its own, smaller decision panel
  because a mapping has no correction.
- **Timeline screens (M8)** are one module, `web/modules/timeline`, composed by the page `/subjects/:id/timeline`: the filters (one row, kept in the
  address), the overview, and the list. It imports no other module; it shows a fact through the shared `components/fact/` display. The overview is
  plain HTML and CSS positioned in pixels (so marks stay a readable size and it follows the window), is `aria-hidden`, and is **a pointer aid**; the
  list under it holds every fact in words and is the keyboard and screen-reader path, and the two light each other's entries. Its geometry (periods
  as whole days, the axis, ticks, rows) is pure code in `geometry.ts`, tested without a screen.
- **Synthetic data screens (M10)** are one module, `web/modules/synthetic`, composed by the page `/synthetic` (the batches, newest first, each saying how much of it exists and whether it is finished, and a generator form behind the page's main action). The Subjects page reads `?batch=` to list one batch's subjects and marks an evaluation subject; a subject page of an evaluation subject offers no upload, and a document page of an evaluation subject offers no new version and no assignment, and says why. The module imports no other module, and the pages compose it with `subjects`.
- **Provenance screens (M9)** are one module, `web/modules/provenance`, composed by two pages: `/facts/:id/provenance` (the fact, its source document, its evidence with roles, how it was found, and its review history, with in-page links) and `/data-health` (the report of the integrity checks, grouped by family, with a banner whose words never call a not-run check a pass). Every fact display links to the first through the shared `components/fact/FactProvenance`, and the history list is shared with the review workspace (`components/fact/HistoryList`). The module imports no other module; the codes of the checks are listed in `checks.ts` so that the compiler confirms both languages have their text, and a backend test compares that list with the catalog.
- **i18n and formatting are in `core/`.** No component formats dates, numbers, or units itself and no
  user-visible string is hardcoded outside the translation layer. The UI is available in Thai (the default)
  and English, switched in the header and remembered in the browser; both translation files must have
  exactly the same keys (checked at compile time and by a test). Dates and numbers follow the *browser's*
  locale, not the UI language.
- Server state (fetching, caching, polling of processing runs) is isolated in `core/` and each module's
  data layer; presentation components are given data and callbacks.
- Every screen defines loading, empty, error, and partial states.
- The UI always displays that outputs are for research use only (PROJECT.md §8).
- Stack: React, TypeScript, Vite, React Router, TanStack Query, CSS Modules with design tokens, i18next
  (ADR-0009). The API client is generated from the OpenAPI contract (ADR-0010).

### 5.1 Visual language

The look is "marginalia": ink on paper, quiet everywhere except one place. It is defined by the tokens in
`web/src/core/theme/tokens.css`; these are the rules to keep as the app grows.

- **Shell.** A side bar on wide screens and a menu on narrow ones, because the roadmap adds many sections and a
  row of links across the top cannot hold them. A page has a header (title, introduction, and its **main action
  as a button beside the title**), then its content. A form that creates something opens in a panel under the
  header when that button is pressed (`useDisclosure`), instead of living at the bottom of a long page.
- **The marker.** The yellow marker-pen highlight (`SyntheticMarker`) says "synthetic data only" and nothing else.
  It is the one loud element, so it must stay rare. Never use the marker colour for anything else.
- **State is never colour alone.** Every state is an icon plus words (`StatusIndicator`, `Message`). The same goes
  for the provenance states later milestones add (origin, verification, certainty).
- **Records are lists, not wide tables.** `RecordList` shows columns on wide screens and folds each record's
  values under its name on narrow ones, so no page scrolls sideways. Each value carries its column name for
  assistive technology. Use a real table only for data that is truly tabular and needs comparing across rows.
  Sequences of events are timelines (`AssignmentHistory`).
- **Type.** IBM Plex Sans for Latin, Plex Sans Thai for Thai (drawn to match), Plex Mono for hashes and
  identifiers (ADR-0009, amendment). Sentence case everywhere: no all-caps labels, which also do not exist in Thai.
  Thai headings get more line height and no negative letter-spacing (`:lang(th)` in `global.css`).
- **Colour and contrast.** Ultramarine for actions, links, and focus; neutrals for everything else; green and
  red only for state. Every text pair is at least 4.5:1 and the edge of every form control at least 3:1, in light
  and dark. Compute a new pair before adding it.
- **Direction-ready.** New CSS uses logical properties (`inline-size`, `margin-inline-start`, `inset-block-start`)
  rather than left and right, so the layout can mirror for right-to-left languages.
- **Motion.** One orchestrated moment: the marker is drawn once when a page loads. Everything else moves only in
  answer to a person's action. All motion is removed for people who ask for reduced motion.

---

## 6. Data Flow

### 6.1 Document ingestion

```text
POST document  ->  controller  ->  document service
   1. hash content; if (document, hash) exists -> return existing version
   2. write blob to document storage (immutable)
   3. insert document + document_version rows (the subject is optional: an unassigned document is
      retained but blocked from subject-dependent stages; see DATA-MODEL 3.2a)
   4. return 201 with the version

Ingestion itself enqueues nothing. Parsing is started explicitly (`POST .../versions/{id}/parse`, M3);
automatic chaining after upload would be a later, explicit decision.
```

### 6.2 Document processing flow

Each stage is a `processing_run` with a status; stages are chained by services, not by hidden events.
Except for `parse`, every stage requires the document to be assigned to a subject.

```text
parse  ->  extract  ->  normalize  ->  (verification queue)
   \->  chunk  ->  embed          (search branch, independent of extraction; `chunk` is built (M11), and so are the `embed` stage (M12, S3), retrieval over embeddings (S4), and hybrid retrieval (S5))
```

| Stage | Deterministic? | Output |
|---|---|---|
| `parse` | Yes | Segments with text and locations for one document version |
| `chunk` | Yes | Retrieval chunks derived from segments. **Implemented in M11** ([ADR-0024](adr/0024-keyword-search-and-text-chunks.md)): requested by a person, one run per (parse, chunker version), refused without a subject (`subject_required`) or a parse (`parse_required`); the chunks are pieces of segments with their offsets, and reassigning a document is refused once one exists |
| `extract` | AI-assisted | Fact proposals with evidence spans (validated; see AI-ARCHITECTURE) |
| `normalize` | Mostly deterministic | Concept mappings; AI may suggest candidates, never assign unverified codes. **Implemented in M7** ([`TERMINOLOGY.md`](TERMINOLOGY.md)): rules first, a model only for what they leave, a code outside the list it was shown discarded and counted |
| `embed` | Model call | Vectors for chunks (only when search milestone needs it) |

Parsing is re-runnable: a new parser version produces a new set of segments for the same version; old
segments and facts that reference them remain valid and traceable. (Implemented in M3: see
[`PARSING.md`](PARSING.md). Asking for the same parser on the same version again changes nothing.)

How a run is executed (M3, ADR-0013): the worker claims the oldest queued run (`FOR UPDATE SKIP LOCKED`),
runs the handler for its stage, and records `succeeded` in the same transaction as the handler's output; a
failure rolls the output back and is recorded as an error code, with up to three attempts for failures worth
retrying. A run whose worker has been silent for ten minutes is failed and retried.

**Two-phase stages (M5a, ADR-0013 amendment, accepted 2026-10-14).** A stage that calls a model cannot run inside that
transaction (ADR-0014), so it has two phases: `prepare` runs with no transaction open (it reads its input in short
transactions, calls the model, validates, and keeps the proposals in memory, sending a heartbeat before each slow
step so that the ten minutes measure silence rather than total time), and `commit` runs inside the worker's
transaction, which also marks the run `succeeded`. Output and success still commit together or not at all.
`parse` stays a single-phase handler. The entry point (`__main__`) builds the configured provider and hands the
worker the `extract` and (M7) `normalize` stages; `processing` still imports nothing but `platform`.

### 6.3 AI processing flow

Summarized here; authoritative detail in `AI-ARCHITECTURE.md`.

```text
worker picks job -> build prompt (versioned) from segments -> call model via provider interface
  -> store invocation metadata, and the raw output in its separate payload table
  -> parse -> schema-validate -> domain-validate (incl. quote-in-source check)
  -> persist facts (origin=ai_extracted, verification=unverified) + evidence links
  -> record validation outcome on the run
```

Failures at any step are recorded on the run and invocation; nothing partial becomes a fact.

Implemented in M5a for conditions, as `prepare` (select, ask, validate; no transaction) and `commit` (store facts and
evidence and mark the run `succeeded`; one transaction), all or nothing per run. Detail: [`EXTRACTION.md`](EXTRACTION.md).

### 6.4 Verification

```text
reviewer opens queue -> sees fact beside source passage -> verify | correct | reject
  -> verification service records decision (who, when, before/after, reason)
  -> fact service applies state change / writes corrected revision
```

Implemented in M6 (ADR-0018): one transaction takes a row lock on the fact, checks the request against where the fact stands
(the expected decision number, the move table, the reason), writes a correction as a new revision, records the decision, and
moves the fact onto it. Locking makes two reviewers take turns; the database then refuses any combination the code got wrong.
The model is not involved, and nothing verifies automatically.

### 6.5 Read paths

- **Timeline/exploration:** SQL over facts and their temporal context; filters by state/origin.
- **Search:** keyword (database full-text) first, **built in M11**: `GET /subjects/{id}/search` over the prepared (chunked) versions and the current words of facts of one subject, ranked by `ts_rank_cd`, in two lists. Retrieval by meaning is built (M12, S4: `mode=semantic`, over the vectors of the test-only fake embedder, scanned in Python), and so is hybrid retrieval (S5: `mode=hybrid`, reciprocal rank fusion of the two lists); no latency or memory figure exists for either, and none is claimed.
- **Grounded answers:** retrieve evidence → generate → deterministic citation check → stored as an
  `ai_interpretation`, never as a fact.

---

## 7. Infrastructure Boundaries

| Boundary | Rule |
|---|---|
| Browser ↔ API | Only HTTPS JSON via the OpenAPI contract. The browser never talks to the database, storage, or model providers. |
| API/Worker ↔ Postgres | Only through `repo/` code. One schema owner (the migrations). |
| API/Worker ↔ document storage | Only through the `document` module's storage code. Blobs are immutable; keyed by content hash. |
| Backend ↔ model providers | Only through the `ai` module's provider interface. No other module imports a provider SDK. |
| API ↔ Worker | Only via the job table. No direct calls. |
| Environment | Secrets and endpoints come from configuration/environment, never from code or the repository. |
| Network egress | In production-like settings, the worker is the only component that needs outbound access to model providers. |

---

## 8. External Integrations

All integrations are optional and introduced by ADR when needed.

| Integration | When | Boundary |
|---|---|---|
| AI model provider(s) | M5a: the Anthropic Messages API through a standard-library adapter ([ADR-0016](adr/0016-model-provider-and-secrets.md), accepted 2026-10-14); the default is the offline replay provider. Document text leaves the machine with a live provider | `ai` module provider interface; replaceable; a deterministic fake/replay provider is always available |
| Standard terminologies (coding systems) | Normalization milestone | Loaded into `terminology` tables; licensing evaluated first |
| FHIR / interoperability | Interop milestone | `interop` module maps to/from internal facts; internal model is not shaped by FHIR |
| OCR / document parsing libraries | When non-text documents are needed | Behind the `document` parse stage; output must still be segments with locations |
| Object storage | Only if local storage proves insufficient | Same storage interface |

---

## 9. Testing Architecture

Aligned with AGENTS.md §9. Normal CI uses **no live external LLM**.

| Level | Scope | Notes |
|---|---|---|
| Unit | Pure logic: validators, normalization rules, temporal handling, formatters | Fast, no I/O |
| Repository / database | Repos against a real PostgreSQL, migrations applied from empty | Verifies constraints actually reject bad data. No mocking the database |
| Service/integration | Services with real DB and fake AI provider | Covers workflows and transactions |
| API / contract | HTTP requests against the running app; response shapes checked against the OpenAPI contract | |
| Frontend | Component tests for states (loading/empty/error); accessibility checks | |
| End-to-end | A few critical journeys (upload → process → review → timeline) with the fake provider | Kept small |
| AI evaluation | Golden datasets run through pipelines; metrics and regressions | Deterministic provider/recorded outputs in CI; live-model evaluation is a separate, explicitly invoked run |
| Adversarial | Prompt injection in documents, fabricated citations, malformed model output | Part of AI evaluation and CI |

Test data is synthetic, generated or hand-authored, and stored as fixtures. Golden ground truth lives
in evaluation fixtures, never in application tables a pipeline could read. Since M10 a generator makes
the data and the key together, deterministically from a seed, and two generated golden files are checked in.

---

## 10. Observability

- **Structured logs** with correlation IDs per request and per processing run.
- **Run records are the primary audit trail** for pipelines: stage, status, timings, model, prompt
  version, validation result, error class (stored in `processing_run` and `ai_invocation`, queryable with SQL).
- **Metrics** (counts, durations, failure rates per stage; queue depth) exposed in a standard format
  when operational needs appear; not required for early milestones.
- **No medical content in logs, metrics, traces, or error messages.** Log identifiers and sizes, not text.
  A logging helper at the `platform` level provides a safe default; tests assert that known synthetic
  document text does not appear in logs.
- Model input is not stored by default (it is reproducible); raw model output is stored in a separate
  payload table, internal-only, with a retention and purge policy (DATA-MODEL 3.15). Neither ever goes
  to log streams, metrics, or error messages.

---

## 11. Local Development Architecture

Goal: a new engineer runs the full system with synthetic data, offline, in a few commands.

- PostgreSQL runs as a **project-local cluster** managed by `scripts/db.sh` (git-ignored `.local/`,
  `127.0.0.1:54329`, no container runtime required); backend and web run natively with hot reload; the
  browser reaches the API through the Vite dev server's `/api` proxy (ADR-0011). CI uses a
  PostgreSQL service container. A compose file may be added later by amendment.
- Default AI provider in development is the **fake/replay provider**: deterministic, offline, free.
  Real providers require explicit configuration and are never needed for tests.
- Document storage is a local directory ignored by version control (`.local/storage`; ADR-0012).
- One documented command each for: set up, migrate, seed synthetic data, run API, run worker (`make worker`,
  M3), run web, run tests, run lint/format, and the smoke evaluation (`make eval`, M4). Parsing needs the worker
  running next to the API. `python -m medatlas ai show|purge` inspects and purges AI call records.
- Seed data comes from the `synthetic` module. Since M2, `make seed` loads the checked-in, hand-authored
  synthetic fixtures (`backend/fixtures/synthetic/`). Since M10, `make synthetic` (or `python -m medatlas
  synthetic generate`, or the **Synthetic data** page) generates invented subjects and documents from a seed,
  and `make eval-synthetic` runs the checked-in generated datasets through the pipeline with a perfect reader
  of their key. Nothing is downloaded from real sources.
- Configuration through environment variables with a committed example file containing no secrets.

---

## 12. Security and Privacy Baseline

- Synthetic data only; a `synthetic` flag is mandatory on subjects and documents, with database checks
  (see DATA-MODEL).
- Treat document content as untrusted input (it can contain prompt-injection text and malformed files):
  validate media type and size, never execute content, sanitize rendering in the UI.
- Secrets only via environment/secret store. Dependencies pinned and reviewed.
- Authentication, authorization, and audit become required before any multi-user deployment and are
  designed in their own milestone. **Until then the system is single-user and local only; it must not be
  exposed on a network.** References to "access-controlled" storage of raw model output (DATA-MODEL,
  AI-ARCHITECTURE) mean a separate payload table with no HTTP exposure now, and real access control
  once auth exists.

---

## 13. Open Decisions (to be resolved by ADR)

Decisions already made in this document are recorded in [`adr/`](adr/README.md): ADR-0001 to ADR-0005
(modular monolith, fact state model, AI trust boundary, Postgres job queue, unassigned documents and
subject assignment) are accepted.

The stack (backend, database access, migrations, frontend, API contract, local development) was decided in
M1: ADR-0006 to ADR-0011 (accepted 2026-10-03).

| Decision | Needed by |
|---|---|
| ~~Exact row-locking technique and retry-attempt representation~~ | Decided in M3: [ADR-0013](adr/0013-processing-runs-and-the-worker.md) (accepted 2026-10-13) |
| ~~Document storage implementation~~ | Decided in M2: ADR-0012 (accepted 2026-10-03) |
| ~~AI provider(s), models, and any orchestration framework~~ | Decided in M5a: [ADR-0016](adr/0016-model-provider-and-secrets.md) (accepted 2026-10-14): Anthropic Messages API, thin adapter, no framework, no SDK |
| ~~How a stage can call a model without a transaction being open~~ | Decided in M5a: the two-phase stage, heartbeat, and runtime guard in the 2026-10-13 amendment to [ADR-0013](adr/0013-processing-runs-and-the-worker.md) (accepted 2026-10-14) |
| ~~Full-text search approach~~ | Decided in M11: [ADR-0024](adr/0024-keyword-search-and-text-chunks.md) (accepted 2026-10-24): PostgreSQL built-ins, the `simple` configuration, no extension |
| Vector search approach (default proposal: a vector extension) | M12 |
| Terminology systems and licensing | Normalization milestone |
| Authentication and multi-user model | Before any shared deployment |

---

## 14. Explicitly Not Part of This Architecture (Yet)

No microservices, message broker, event sourcing, CQRS split, separate vector database, graph database,
workflow engine, GraphQL, or multi-tenancy. Each could be proposed later by ADR with a concrete problem
statement. The knowledge-graph capability in PROJECT.md is initially served by relational data; a graph
store requires its own ADR.
