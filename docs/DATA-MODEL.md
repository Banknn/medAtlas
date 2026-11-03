# MedAtlas: Conceptual Data Model

This is the **conceptual** model: entities, relationships, lifecycles, and the rules the model must
enforce. It is **not** SQL. Table names, column types, and exact constraints are decided in migration
milestones, which may refine this document (and must update it when they do).

Related: [`PROJECT.md`](PROJECT.md) (concepts), [`ARCHITECTURE.md`](ARCHITECTURE.md) (modules),
[`AI-ARCHITECTURE.md`](AI-ARCHITECTURE.md) (AI processing). Rules: [`/AGENTS.md`](../AGENTS.md).

Entities are introduced by the milestone that needs them. **Implemented so far (M10; M9 added no entity and no migration, and M10 added no table: it extended `synthetic_batch` and the purposes of `subject`, migration 0018):** `app_user`,
`synthetic_batch`, `subject`, `document`, `document_subject_assignment`, `document_version` (M2),
`processing_run` and `segment` (M3), `prompt_version`, `ai_invocation`, `ai_invocation_payload`,
`eval_dataset`, `eval_case`, `eval_run`, and `eval_result` (M4), `ai_invocation_rejection`, `fact`, `fact_revision`,
`fact_condition`, `source_span`, and `evidence_link` (M5a), and `fact_observation`, `fact_medication_statement`, and
`fact_temporal` (M5b), plus the optional document date on `document_version` (M5b), and `verification_decision` (M6) with the
changes it made to `fact` and `fact_revision`, and `terminology_system`, `concept`, `concept_term`, and `concept_mapping` (M7) with the
second target it gave `verification_decision` and the stage it gave `processing_run`, and `fact_procedure` and `fact_event` (M8) with the
two kinds of fact they hold. Where building an entity refined this
model, the section carries an **Implemented (M2)**, **(M3)**, **(M4)**, **(M5a)**, **(M5b)**, **(M6)**, **(M7)**, **(M8)**, or **(M10)** note. Everything else here is
still design only.

---

## 1. Modeling Principles

1. **Sources are immutable.** Document versions and their stored bytes never change.
2. **Facts are statements with provenance, not truths.** A fact says "document X states Y", with state
   and certainty. It does not claim Y is clinically true.
3. **Three independent dimensions describe any fact** (resolving the open question in PROJECT.md §13.1):
   - **Origin:** who/what produced it.
   - **Verification state:** what a human has done with it.
   - **Certainty:** how sure the source or system is.
   Plus **missing information** as an explicit record, not an absent row.
4. **Never overwrite; supersede.** Corrections and re-extractions create new revisions; history remains.
5. **Raw, extracted, and normalized forms coexist.** Original wording is kept next to normalized values.
6. **AI interpretation is not a fact.** It lives in its own entity and cannot be promoted to a fact
   without going through extraction-style validation and human verification.
7. **Relational first.** Stable, queryable concepts get columns and tables. JSONB only for raw AI output,
   raw provider data, and flexible metadata.
8. **The database enforces what it can**: foreign keys for provenance, checks for state combinations,
   uniqueness for idempotency.
9. **Synthetic only.** Subjects and documents carry a mandatory synthetic marker.
10. **This model is the destination; milestones build slices.** Enumerations (origins, fact types,
    stages, relation kinds) contain only the values the current milestone uses and grow by migration.
    Listing a value here does not authorize creating it early (ROADMAP §3).

### Mapping from PROJECT.md information categories

| PROJECT.md category | Where it lives |
|---|---|
| Source information | `document_version`, `segment`, `source_span` |
| AI-extracted | `fact.origin = ai_extracted` |
| Normalized | `concept_mapping` (and normalized value fields on a fact) |
| Human-verified | `fact.verification_state` in (`verified`, `corrected`) |
| AI-generated interpretation | `ai_interpretation` |
| Inferred | `fact.origin = inferred` (with required evidence links to supporting facts) |
| Uncertain | `fact.certainty` and `fact.confidence` |
| Missing | `information_gap` |

**Terminology note.** "Source information" is the document itself and is never a fact. A statement taken
from a source is an *extracted* fact (`ai_extracted` or `rule_extracted`); a statement a person types in is
a `human_entered` fact. "Normalized" is not an origin: normalization adds a `concept_mapping` and
normalized values to an existing fact and never creates a new fact. A conclusion drawn from other facts is
an `inferred` fact (§3.6).

---

### Table ownership and write rules

Every table has exactly one **owning module** (ARCHITECTURE §3). Rules:

- Only the owning module's `repo/` reads or writes its tables directly. Other modules go through the
  owner's `service/`.
- **Foreign keys across modules are allowed and expected** (they carry provenance). A foreign key does
  not create a code dependency: code holds ids and types, not the other module's repo.
- A workflow that spans modules runs in **one transaction opened by the calling service**
  (e.g., `verification` records a decision and calls the `fact` service to apply the state change).
- Reporting reads across modules go through the owner's service or a clearly named read-only query in
  the consumer, documented as such.

| Owner module | Tables |
|---|---|
| `user` | `app_user`, `audit_event` |
| `subject` | `subject` |
| `synthetic` | `synthetic_batch` |
| `document` | `document`, `document_subject_assignment`, `document_version`, `segment` |
| `processing` | `processing_run` |
| `ai` | `prompt_version`, `ai_invocation`, `ai_invocation_payload`, `ai_invocation_rejection` (M5a) |
| `fact` | `fact`, typed detail tables (M5a: `fact_condition`; M5b: `fact_observation`, `fact_medication_statement`; M8: `fact_procedure`, `fact_event`), `fact_temporal` (M5b), `fact_revision`, `source_span`, `evidence_link`, `fact_relation` (M5a, M5b, M6, and M8 built all but `fact_relation`); M6 adds the reviewer's revisions to `fact_revision` and `last_decision_number` to `fact` |
| `terminology` | `terminology_system`, `concept`, `concept_term` (M7), `concept_mapping` |
| `verification` | `verification_decision` (M6; M7 gave it a second target, a mapping) |
| `search` | `text_chunk` (M11); `embedding` (M12: written by the `embed` stage; nothing reads it yet) |
| `research` | `ai_interpretation`, interpretation claims, `information_gap`, agent step/tool-call records |
| `evaluation` | `eval_dataset`, `eval_case`, `eval_run`, `eval_result`, `experiment` |
| `interop` | external identifier mappings (import runs are `processing_run`s) |

`evidence_link` belongs to `fact` even when it supports an interpretation: `research` creates evidence
for an interpretation by calling the `fact` evidence service, so evidence integrity rules live in one
place. `timeline` owns no tables (M8 built its module: a read of `fact`, with no table). `provenance` owns none either (M9): it reads the records of `fact`, `document`, `processing`, `ai`, and
`verification` and checks them (ADR-0022). Its fact view reads through several services, each in its own transaction, so it is not one snapshot; its integrity report is read in one snapshot, with a statement timeout that
applies to each SQL query and not to a whole check or request.

---

## 2. Entity Overview

```text
subject 1───* document 1───* document_version 1───* segment
               document 1───* document_subject_assignment
                                   │                   │
                                   │ (parse run)       │ referenced by
                                   ▼                   ▼
                            processing_run 1───* ai_invocation *───1 prompt_version
                                                 ai_invocation 1───0..1 ai_invocation_payload
                                   │
                                   │ produced
                                   ▼
subject 1───* fact 1───* fact_revision        fact *───* source_span (via evidence_link)
              │   ╲                              ▲
              │    └─ typed detail (observation, condition, medication_statement,
              │                     procedure, event)
              ├───* concept_mapping *───1 concept *───1 terminology_system
              ├───* verification_decision *───1 app_user
              └───* evidence_link (to source_span or to another fact)

subject 1───* information_gap
subject 1───* ai_interpretation 1───* evidence_link
document_version 1───* text_chunk 1───* embedding           (text_chunk: M11; embedding: M12)
eval_dataset 1───* eval_case 1───* eval_result *───1 eval_run   (evaluation milestone)
audit_event                                                    (when auth/audit is introduced)
```

---

## 3. Entities

Each entity lists: purpose, important fields, relationships, lifecycle, provenance, verification.

### 3.1 `subject`

**Purpose.** The person medical information is about. Always synthetic in this repository.

**Important fields.** id; display label (pseudonymous, never a real name); `is_synthetic` (must be true
in every environment this repository defines); optional recorded sex and birth date *as recorded* with
a precision indicator (year / month / day); `purpose` (`research` or `evaluation`; evaluation subjects
are isolated from research views, see 3.18); `synthetic_batch_id` (see 3.17).

**Relationships.** Has many documents, facts, interpretations, information gaps.

**Lifecycle.** Created by the synthetic generator or an import of synthetic data. Soft-archived, not
deleted, while any document or fact references it.

**Provenance.** Origin of the synthetic subject (batch/generator/seed). Demographics on a subject are
**not** facts and carry no clinical weight; clinically relevant demographics extracted from a document
are facts.

**Verification.** Not applicable.

**Notes.** A document may exist without a subject; see 3.2a. Facts always require a subject.

**Implemented (M2).** The database refuses a subject that is not synthetic. `purpose` accepts only `research`
(`evaluation` arrives with the evaluation milestone, by migration). `recorded_sex` is one of `female`, `male`,
`other`, `unknown`, or absent. A birth date is stored as the **first day of the period it was recorded for**
plus its precision, and a check refuses a date that claims more precision than it has (a year-only date must be
January 1st). `synthetic_batch_id` is set for subjects loaded from fixtures. Soft-archiving is not implemented:
nothing deletes or archives subjects yet.

**Implemented (M10).** `purpose` now accepts `evaluation` (migration 0018, [ADR-0023](adr/0023-synthetic-data-generator-and-evaluation-subjects.md), Accepted). A subject that belongs to a batch has the
batch's purpose (a composite foreign key on the batch and its purpose), and an **evaluation subject belongs to a batch** (a check): the generator makes them, and nothing else does. "Isolated from research
views" means this and nothing wider: `GET /subjects`, `GET /documents`, `GET /review/facts`, and `GET /review/mappings` list **research subjects' records unless asked** (`purpose`: `research`, `evaluation`, or
`all`); one subject, document, fact, or mapping read by its id, a subject's timeline and documents, a batch's subjects, a fact's provenance, and the integrity report are never filtered. A document cannot be
uploaded for, assigned to, or moved from an evaluation subject except by the generator that made it (`409 evaluation_subject`), and **a document of an evaluation subject never gets another version, not even bytes
it already has** (`409 evaluation_document_immutable`). These rules are held by the services, not by the database, and no integrity check looks for a breach (ADR-0023). Generated subjects are labelled `GEN-<seed>-<number>`; the display label is a
pseudonym like any other and carries no real name.

### 3.2 `document`

**Purpose.** The logical identity of a source artifact (for example, "discharge summary from Hospital A,
March"). Groups versions.

**Important fields.** id; subject (nullable) and `subject_state` (`unassigned` or `assigned`; a check
requires `assigned` exactly when a subject is set); document type (discharge summary, lab report, note,
letter, other); source description (free text, synthetic); `is_synthetic`; created_at.

**Relationships.** Has many `document_version`.

**Lifecycle.** Created at first ingestion. Never deleted while versions exist.

**Provenance.** Where it came from: upload, synthetic generator, import. Recorded on the first version.

**Verification.** Subject assignment has its own append-only history (3.2a). Whether confirming or
correcting the document *type* uses `verification_decision` or `audit_event` remains open (§6).

**Implemented (M2).** `document_type` is one of `discharge_summary`, `lab_report`, `note`, `letter`, `other`,
chosen by the uploader and not verified. `source_description` is optional free text (at most 500 characters,
never blank). A nullable `synthetic_batch_id` records fixture provenance, because an unassigned fixture
document has no subject to carry it. There is no ingestion-method column: upload is the only way a document
arrives, and the generator and imports add one when they exist. The state check, the synthetic check, and the
rule that a document with versions cannot be deleted are enforced by the database.

### 3.2a Unassigned documents and subject assignment (ADR-0005)

**Purpose.** Retain a source safely before anyone knows whose it is, while blocking every workflow that
needs a subject identity.

**States.** `unassigned` (no subject) and `assigned`. There is no `proposed` state: no AI or pipeline
step decides or suggests a subject (AI-ARCHITECTURE §5.2). Automatic suggestion is unscheduled.

**Ingestion.** An upload may omit the subject. The source is fully retained (bytes, hash, version,
metadata) either way.

**Allowed while unassigned:** store, list, view, download the original, and `parse` (deterministic and
subject-independent, so a person can read the structure when deciding who the document belongs to).

**Blocked while unassigned:** every stage or workflow whose output is attributed to a subject or enters
subject-scoped retrieval: `extract`, `normalize`, `chunk`, `embed`, answering or agent work over its
content, timeline, and export. Enforced as a precondition in the owning service (clear error, no work
queued), and structurally: facts require a subject, an evidence span's document must belong to the
fact's subject (checked by the integrity tooling and by the database where expressible), and
retrieval excludes unassigned documents.

**Assignment.** An explicit action by a user. It writes an append-only `document_subject_assignment`
row (document, new subject, previous subject or none, action `assign` or `reassign`, user, timestamp,
reason; reason required for `reassign`) and updates the document, in one transaction.

**Reassignment.** Allowed only while **no subject-attributed derived data exists** for the document: no
facts (in any state, including rejected), no chunks or embeddings, and no interpretation or evidence
link that refers to it. Parse output is subject-independent and does not block. Once derived data
exists, reassignment is not supported; the remedy is to ingest the bytes again as a new document under
the correct subject. A "move and re-derive" workflow is unscheduled and needs its own decision.
Returning a document to `unassigned` is not supported.

**Provenance.** Who assigned, when, from what, and why is always recoverable; the ingestion actor and time
are on the first version. Introduced in M2, the first milestone with unassigned documents.

**Implemented (M3).** M3 adds parse output (segments). As specified above, it is subject-independent and does
not block reassignment; a test parses a document and then assigns and reassigns it. The standing obligation
below is unchanged: segments are not "derived data" in the sense of this rule, so M3 adds no check.

**Implemented (M2).** An upload *with* a subject also writes an `assign` row (no reason), so the history holds
every change of ownership, including the first, and the document's subject always equals the latest row's
subject. `assign` needs an unassigned document; `reassign` needs an assigned one, a reason, and a different
subject. The document row is locked while this is decided, so two people cannot both assign it. The database
makes the history append-only (update and delete are refused) and checks the combinations above. The
"no derived data" rule for reassignment has nothing to check in M2, because no derived data exists; **every
milestone that introduces facts, chunks, embeddings, interpretations, or evidence links for a document must add
its check to the reassign workflow (`document/service/assignment_service.py`), with a test, before it ships.** *(Met for facts in M5a, for chunks in M11, and for embeddings in M12, below; it remains open for
interpretations.)*

**Implemented (M5a).** The check for facts is in place: `create_assignment` refuses a `reassign` with `409
document_has_derived_data` when any fact comes from, or cites, the document (`fact_service.document_has_facts`, which
looks at the producing run's version and at every evidence link). The document row is locked while this is decided, and
the extract stage's commit locks the same row and re-reads the subject before it stores facts, so a fact can neither
slip in between the check and the change nor be attributed to a subject the document no longer has (the attempt fails
`source_unavailable` and is retried). Tests: `tests/db/test_extract_stage.py`, `tests/api/test_extraction.py`. The
obligation stands for embeddings and interpretations (M12 and later).

**Implemented (M11, [ADR-0024](adr/0024-keyword-search-and-text-chunks.md), accepted 2026-10-24).** The check for chunks is in place: `create_assignment` refuses a `reassign` with `409
document_has_chunks` when any version of the document has a succeeded `chunk` run (it asks `processing`'s run service, so `document` does not depend on `search`). The chunk stage locks the document row and re-reads the
subject before it stores chunks, as the extract stage does, and a document with no subject is never chunked (`409 subject_required`) or searched. A failed or queued chunk run holds no chunk and does not block
reassignment. Tests: `tests/db/test_chunk_stage.py`, `tests/api/test_search.py`.

### 3.3 `document_version`

**Purpose.** One immutable set of bytes for a document. A "new version" is new bytes, never an edit.

**Important fields.** id; document; version number; content hash (SHA-256); storage reference;
media type; size; original filename; ingested_at; ingested_by; document date as stated in the source
(optional, with precision).

**Relationships.** Belongs to a document. Has many segments (per parse run), text chunks, processing runs.

**Lifecycle.** Created once; immutable. Status of processing is on `processing_run`, not on the version.
Uniqueness: (document, content hash) prevents duplicates and gives idempotent upload.

**Provenance.** Hash proves integrity; ingestion actor and time recorded.

**Verification.** Not applicable (the source is the source).

**Implemented (M2).** Stored: version number (unique per document), SHA-256 content hash (unique per document),
`storage_ref` (internal, never returned by the API; ADR-0012), media type (`text/plain` or `text/markdown`),
size, a sanitized original filename (display only), `ingested_at`, and `ingested_by`. The database refuses any
update or delete of a version. The optional document date *as stated in the source* is **not** implemented: no
M2 code reads or writes it. Bytes are verified against the hash on every read.

**Implemented (M5b, [ADR-0017](adr/0017-temporal-context-document-date-and-new-fact-types.md), accepted 2026-10-15).** The document date
is implemented as `document_date` and `document_date_precision` (`year`, `month`, `day`), set together or not at all, with
the same start-of-period rule as a subject's birth date (migration 0013). It is the date a person **records when they upload
the version**, "as recorded": nothing verifies it, and it is never read from the text, taken from the upload time, or
defaulted. A version is immutable, so the date is set when the version is inserted and never afterwards: versions that
existed before M5b, and versions uploaded without one, have none. It is the only anchor for resolving a relative time (3.8).

### 3.4 `segment` (document location)

**Purpose.** A addressable piece of a parsed document: page, section, paragraph, table, table cell, or
line. Segments are the units evidence points to.

**Important fields.** id; document_version; **parse run** that produced it; kind; ordinal and path in
the document structure (e.g., page 3 > section "Medications" > paragraph 2); the segment's text;
optional layout data (page number, bounding box) for scanned or PDF sources; parent segment.

**Relationships.** Belongs to a version and to the `processing_run` (stage `parse`) that produced it.
Referenced by `source_span`, `text_chunk`.

**Lifecycle.** Immutable once written. Re-parsing with a new parser version creates a **new set** of
segments; old segments remain because existing evidence points at them. "Current parse" for a version
is determined by the latest successful parse run.

**Provenance.** Parser name and version, via the parse run.

**Verification.** Not applicable. Parser errors are handled by re-parsing, not editing.

**Implemented (M3).** The parsers, kinds, paths, and rules are in [`PARSING.md`](PARSING.md). Stored: `kind`
(`section` or `paragraph` only), a 1-based `ordinal`, `path`, `parent_id`, `text`, the document version, and the
parse run. Layout data (page, bounding box) is not stored: nothing produces it yet. The database enforces that a
segment's version is the version its run parsed; that its parent is a *section* of the *same run* (a composite
foreign key on a generated `parent_kind` column); that it has a parent exactly when its path has more than one
step; that its path's last step matches its kind; that ordinal and path are unique within a run; and that
segments cannot be updated or deleted. A segment's text is an exact, in-order piece of the normalised source,
which parser tests check. "Current parse" is the most recently finished successful run of stage `parse`.

**Implemented (M11).** Migration 0019 adds one uniqueness constraint, `(id, parse_run_id)`, so that a `text_chunk` can name a segment together with the parse it is in (a foreign key needs a unique target). No column,
row, or rule of a segment changes.

### 3.5 `source_span`

**Purpose.** An exact character range inside one segment's text: the precise location that supports a
statement. This is what makes evidence checkable.

**Important fields.** id; segment; start and end offsets into the segment text; **quote snapshot** (the
exact text at that range, stored for display and integrity checking).

**Relationships.** Belongs to a segment. Referenced by `evidence_link`.

**Lifecycle.** Immutable. Created when a fact or interpretation is persisted. Deduplicated by
(segment, start, end).

**Provenance.** Inherited from its segment (and thus the parse run). **Integrity rule:** the quote
snapshot must equal the substring of the segment text at the offsets. The application computes
offsets; model output is never trusted for offsets (see AI-ARCHITECTURE §6).

**Verification.** Not applicable.

**Implemented (M5a).** `source_span (id, segment_id, start_offset, end_offset, quote, created_at)`. Offsets count Unicode code
points, not UTF-16 units (the web app converts). A trigger requires `quote` to be the exact substring of the segment text
at the offsets, so the database refuses a span the text does not contain. Unique by (segment, start, end): a second run
that finds the same words reuses the span. Immutable (`document_reject_row_change`).

### 3.6 `fact`

**Purpose.** A discrete medical statement about a subject, as supported by sources or entered by a
person. The central domain entity. A fact records **what a source says**, not what is clinically true.

**Important fields (common to all fact types).**

- id; subject; **fact type** (observation, condition, medication_statement, procedure, event)
- **assertion attributes** (essential in clinical text): polarity (affirmed / negated), experiencer
  (the subject / family member / other), modality (actual / planned / hypothetical / historical)
- **temporal context:** start, end, precision, relation to the source document date, and its own
  certainty (see 3.8)
- **origin:** `ai_extracted`, `rule_extracted`, `human_entered`, `imported`, `inferred`. Origin is
  **immutable**: no operation changes it after creation
- `entered_by` (user; required exactly when origin is `human_entered`)
- `derivation_kind` (`rule` or `ai`) and `derivation_method` (name and version of the rule or prompt);
  required exactly when origin is `inferred`
- **verification state:** `unverified`, `verified`, `corrected`, `rejected`
- **certainty:** `stated` (source is definite), `hedged` (source is uncertain, e.g. "possible"),
  `unknown`; plus optional model **confidence** score (explicitly *uncalibrated*, informational only)
- original text wording; current revision pointer; `processing_run` that created it (nullable for
  human-entered facts, which reference the entering user instead)

**Typed detail (relational, one table per type).** Stable and queryable, so not JSONB:

| Type | Typical detail fields |
|---|---|
| `observation` | what was measured; numeric value or text or coded value; unit; reference range as stated; flag as stated (e.g., "high") |
| `condition` | condition as stated; clinical status as stated; onset text/date |
| `medication_statement` | substance as stated; dose/route/frequency as stated; status as stated (taking / stopped / planned). A *statement in a document*, never an order |
| `procedure` | procedure as stated; performed/planned (the revision's `modality`); body site as stated *(M8 built the words only, ADR-0021)* |
| `event` | event as stated (an admission, a discharge, a visit); interval (its time); event kind and location as stated *(M8 built the words only, ADR-0021)* |

**Relationships.** Belongs to a subject. Has many revisions, evidence links, concept mappings,
verification decisions.

**Lifecycle.**

```text
(model/rule/human output)
        │ parse → schema-validate → domain-validate     (failures never become facts)
        ▼
   unverified ──verify──▶ verified
        │ ──correct──▶ corrected   (new revision; origin unchanged; correction recorded)
        │ ──reject───▶ rejected    (kept for audit and evaluation; hidden from default views)
```

`reopen` (a decision) returns a `verified`, `corrected`, or `rejected` fact to `unverified`; the
previous decision stays in history.

A fact is never deleted. A verified fact later found wrong is marked `rejected` with a decision record.
Facts derived from it are not modified; the API and UI show that their support has changed (see
"Inferred facts", rule 4).

**Re-extraction rule.** Running extraction again on the same parse must be idempotent and must never
alter a human decision. Before creating a fact, deterministic matching (same subject, type, normalized
value, and evidence span) looks for an equivalent existing fact **in any state**; if one exists, no
duplicate is created and the new run is recorded against it as corroboration. Only genuinely new
proposals become new `unverified` facts. A newer parse produces new spans, so equivalence is checked on
the normalized value and quote text, and the matching rule is defined at the extraction milestone.

**Provenance (required).**

- `ai_extracted` / `rule_extracted`: must reference a `processing_run`, and at least one `evidence_link`
  to a `source_span`.
- `human_entered`: must have `entered_by`; evidence optional; starts `unverified` (below).
- `imported`: must reference the import run and source system identifier.
- `inferred`: must reference the `infer` processing run that produced it, name `derivation_kind` and
  `derivation_method`, and have at least one evidence link to a supporting **fact** (below).

**Verification.** Human decisions are recorded as `verification_decision`. `verified` and `corrected`
require at least one decision by a user.

**Human-entered facts.** Two different things must not be conflated: *a person asserted this* (origin
`human_entered`, recording who and when) and *someone independently checked this* (verification state).
Entry is a source of the information, not confirmation of it.

- A `human_entered` fact starts `unverified`.
- It becomes `verified` or `corrected` only through a `verification_decision` by a user **other than**
  `entered_by`. The entering user may revise their own entry; that creates a new revision and the fact
  stays `unverified`.
- In single-user local mode there is no second user, so such facts remain `unverified` and are shown as
  "entered by <user>, not independently verified". Allowing self-verification would need an ADR.
- `verified` always means "a reviewer confirmed it against the available sources", not clinical truth.
- No milestone produces `human_entered` facts yet; the rule is fixed now so the model does not change later.

**Inferred facts (ADR-0002 amendment).** An inferred fact is a conclusion drawn from other facts. It is
not stated by a source.

*Allowed producers.* Only an explicitly identified processing step of stage `infer`:

| Producer | `derivation_kind` | Notes |
|---|---|---|
| Deterministic derivation rule (named, versioned, in code) | `rule` | Output is `unverified` until reviewed |
| AI-assisted inference step (versioned prompt; validated like extraction) | `ai` | Proposal only; same validation and state rules as AI extraction |

Nothing else produces inferred facts. Extraction cannot: a proposal with no supporting source quote is
**rejected**, not downgraded to inferred. Normalization adds mappings, not facts. Research answers are
interpretations. A person's own conclusion is a `human_entered` fact with evidence links to the facts they
relied on.

*Rules.*

1. Every inferred fact references the facts it was derived from (evidence links to facts, at least one),
   names the method, and belongs to an `infer` run. Supporting facts must not be `rejected` when it is created.
2. AI inference may cite only fact ids supplied in its prompt (closed world, ADR-0003); a citation outside
   that set rejects the proposal.
3. **An inferred fact never silently becomes a source fact.** Origin never changes. Verifying an inferred
   fact means a reviewer accepts the derivation, not that any source states it; it stays `inferred`.
   Recording that a source states it requires a new extracted or `human_entered` fact with its own span.
4. If a supporting fact is later rejected or corrected, the inferred fact is **not** modified. The API
   computes "support changed" at read time from its evidence links and the UI shows it.
5. Default views mark inferred facts, and a "stated only" filter excludes them. Timelines, search results,
   and answers present them as inferred.
6. **Do not store what can be computed.** Pure, cheap deterministic derivations (age at an event,
   durations, ordering, unit conversion) are computed at read time and are not stored as facts. Only
   derivations that need review or citation, or that are AI-produced, are stored.
7. No milestone produces inferred facts yet (ROADMAP §7). The `infer` stage and the `derivation_*`
   columns are added by the milestone that introduces them.

**Database-enforced rules (examples).** Origin/provenance combinations above (check constraints);
a fact's evidence span must belong to a document of the same subject; `verified`/`corrected` require a
decision row; for `human_entered` facts the deciding user differs from `entered_by`; typed detail row
exists iff fact type matches; origin is never updated.

**Implemented (M5a, [ADR-0015](adr/0015-fact-storage-and-extraction-idempotency.md), accepted 2026-10-14).** Conditions only.
`fact (id, subject_id, fact_type 'condition', origin 'ai_extracted', verification_state 'unverified',
processing_run_id, proposal_key, created_at)`: the CHECK constraints admit exactly those values, so no code path can
store another origin or a verified fact before the milestone that adds it. `processing_run_id` must be an `extract`
run (composite foreign key on a generated `run_stage`). `UNIQUE (subject_id, proposal_key)` makes re-extraction
idempotent: `proposal_key` is a SHA-256 over the subject, the **document version**, the type, the normalised condition and attributes,
and the quote, so a fact is one mention in one version and the same words elsewhere in that version are more evidence
for it, while another document or a later version has its own fact (ADR-0015).
Polarity, experiencer, modality, and certainty live on the revision. There is no `original_wording` column: the
original is revision 1. Not built: other fact types, temporal fields, `entered_by`, `derivation_*`, confidence, the
current-revision pointer (there is one revision), `fact_relation`.

**Implemented (M5b, [ADR-0017](adr/0017-temporal-context-document-date-and-new-fact-types.md) and the amendment of
[ADR-0015](adr/0015-fact-storage-and-extraction-idempotency.md), both accepted 2026-10-15).** `fact_type` now admits `observation` and
`medication_statement` besides `condition` (migration 0014; origin and verification state are unchanged: `ai_extracted`
and `unverified`). Typed content is relational and as stated: `fact_observation (name, value_text, value_numeric, unit,
reference_range, flag)`, where a numeric value is exactly the parse of the value text when that is a plain decimal and is
otherwise null (a check holds the two together), and `fact_medication_statement (substance, dose, route, frequency, status,
status_text)`, where a status is stored only with the words that state it (both set or both null) and an unstated status is
null, never inferred. A medication statement is information, never an order, and nothing is computed, converted, or checked.
A deferred check requires every fact to have the typed content of its type and, for the two new types, its temporal row.
Identity: a condition's `proposal_key` is unchanged byte for byte (a test holds literal M5a hashes); an observation's and a
medication statement's have their own tagged envelopes and include the **time expression** (the model's date words, found in
the time's quote; never the resolved dates), so the same words under different times are different facts. The temporal fields of the design above are **not on
`fact`** (it is immutable) but per revision, in `fact_temporal` (3.8). Not built: other fact types, `entered_by`,
`derivation_*`, confidence, the current-revision pointer, `fact_relation`.

**Implemented (M6, [ADR-0018](adr/0018-human-verification-decisions-and-corrections.md), written as Proposed 2026-10-16, accepted 2026-10-20).**
`verification_state` now admits `verified`, `corrected`, and `rejected` besides `unverified`, and the only thing that moves it is
a decision. `fact.last_decision_number` is new, and a composite foreign key `(id, last_decision_number, verification_state)` ->
`verification_decision (fact_id, decision_number, to_state)` ties the stored state to the decision that produced it; a check
requires every state other than `unverified` to have a decision. A fact still never changes except in those two columns (a
guard trigger compares whole rows, so a column added later stays protected) and is never deleted. At commit a fact must point
at its **latest** decision (two deferred triggers). Origin, subject, type, producing run, and key are unchanged. Existing facts
are unchanged: each is `unverified` with no decision. A rejected fact is left out of the default list of a version's facts
(`include_rejected` brings it back); reading it by id, the review lists, and its history always show it, and the reassignment
check still counts it. Re-extraction adds evidence to a fact in any state and changes no decision; a rejected fact is not made
again.

**Implemented (M8, [ADR-0021](adr/0021-procedure-event-and-the-timeline.md), written as Proposed and accepted 2026-10-22).** `fact_type` now admits
`procedure` and `event` besides the three before (migration 0017). Typed content is the document's words and nothing else:
`fact_procedure (fact_id, revision_number, fact_type, procedure_text)` and `fact_event (fact_id, revision_number, fact_type, event_text)`,
each 1 to 500 characters, with the kind carried by a composite foreign key as for every typed table. Whether a procedure was done or is
planned is the revision's `modality`, not a column. **Not built:** a body site, an event kind, a location (no reader in M8; a kind chosen by
a model is an interpretation). Both kinds are read for a time (3.8), and the commit-time completeness check requires their typed content
and their temporal row. Identity: a procedure's and an event's `proposal_key` each have an envelope tagged with their type and include the
time expression, like an observation's; the three older keys are unchanged and pinned by literal hashes. Existing rows are untouched (a
populated 0016 database upgrades without changing one). A condition still has no time.

### 3.7 `fact_revision`

**Purpose.** History of a fact's content. A correction is a new revision, not an edit.

**Important fields.** id; fact; revision number; snapshot of the fact's content at that revision; reason;
created_by (user or run); created_at.

**Relationships.** Belongs to a fact; the fact points to its current revision.

**Lifecycle.** Append-only. Revision 1 is the original proposal exactly as validated; later revisions
are human corrections. The original AI-produced content is always recoverable.

**Provenance.** Each revision records who or what created it.

**Verification.** A `corrected` state corresponds to a revision created by a reviewer.

*Design note (open):* whether typed detail is versioned per revision or whether revisions store a full
copy is decided at the fact milestone; the conceptual requirement is only that every prior state remains
inspectable.

**Implemented (M5a).** `fact_revision (fact_id, revision_number, fact_type, polarity, experiencer, modality, certainty,
created_by_run_id, created_at)` holds only revision 1, the original as extracted (CHECK `revision_number = 1`). The
typed detail is `fact_condition (fact_id, revision_number, condition_text 1 to 500 characters)`. A deferred constraint
trigger requires every fact to have revision 1, its condition content, and at least one evidence link by commit.
All fact tables are immutable; corrections (revision 2 and later) arrive with M6.

**Implemented (M5b).** Revision 1 of an observation or a medication statement is `fact_revision` plus its typed row
(`fact_observation` or `fact_medication_statement`) plus its `fact_temporal` row, all keyed by `(fact_id, revision_number)`
with the fact type carried by composite foreign keys, so a typed row cannot be attached to a fact of another type. A
correction adds revision 2 with its own typed row, and the original reading stays. *(M6 corrects the typed content and the
assertion attributes only; it adds no temporal row. See the M6 note below and 3.8.)*

**Implemented (M6).** A correction is a revision written by a reviewer. `fact_revision` gains `created_by_user_id`, and
`created_by_run_id` is nullable: a check requires revision 1 to be written by a run and every later revision by a reviewer,
never both. `revision_number` is no longer fixed to 1; revisions are numbered one after another (a trigger), and a deferred
trigger requires a revision after the first to have the typed content of its fact's kind and to be the result of a `correct`
decision by the reviewer who wrote it. A revision is the result of at most one correction. A reviewer sends the whole content
the new revision should have: the four assertion attributes and the typed content of the fact's own kind. The evidence, the kind,
the origin, and the time do not change. The reviewer's words are their own and need not occur in the quote; they are whole texts
within the stored limits, a medication status comes with the words that state it, and an observation's numeric is derived with the
extraction's rule. A correction that changes nothing is refused. Revision 1 and every earlier revision stay immutable, and a fact's
current content is its latest revision's.

**Implemented (M8).** A procedure and an event are corrected like the other kinds: a reviewer sends the whole content of the new revision
(the words, within 500 characters, and the four assertion attributes). The check at commit that a corrected revision has the typed content
of its kind (migration 0015) is replaced by migration 0017 so that it knows the two new tables. A time is still not corrected.

### 3.8 Temporal context

**Purpose.** When something is true or happened, expressed honestly. Clinical text is often vague
("last spring", "two weeks ago", "since childhood").

**Important fields (on the fact):** start and end bounds (each nullable), **precision**
(year / month / day / time), `temporal_basis` (stated absolute date, relative to document date,
relative to another event, unknown), the original temporal phrase, and a temporal certainty.

**Rule.** Relative expressions are stored with the phrase **and** a resolved range plus the anchor used
to resolve it (e.g., document date). Resolution is deterministic code, not model arithmetic. Unknown
time is represented as unknown, never defaulted to the document date.

Timelines are a **query** over facts' temporal context; there is no stored timeline entity.

**Implemented (M5b, ADR-0017, accepted 2026-10-15).** `fact_temporal (fact_id, revision_number, fact_type, basis, phrase,
phrase_evidence_id, temporal_certainty, start_date, end_date, precision, anchor_date, anchor_precision, resolver_version)`,
one row per revision of an **observation** or a **medication statement** (M5b has revision 1 only; a condition has none: M5b adds no time to
conditions, and a fact that was never assessed for time has no row). `basis` is `stated_date`, `relative_to_document_date`,
`unresolved` (the document states a time that code cannot place), or `not_stated` (the document gives none); the last two are
never merged. The database checks the shape each basis requires (`not_stated` has nothing; `unresolved` has its phrase and no
dates; the two resolved bases have bounds, a precision, and, when relative, the anchor), that start is not after end, and that
bounds are period edges that agree with the precision (a year starts on January 1st and ends on December 31st; a month on
its first and last day). `precision` is `year`, `month`, or `day`: time of day is not kept. `anchor_date` is the recorded
document date (3.3) a relative phrase was resolved against, and nothing else is ever used. `temporal_certainty` is the model's
(`stated`, `hedged`, `unknown`); code only lowers it (`stated` to `hedged` when a resolved expression opens with a hedging
word) and never raises it. `phrase` is the model's wording of the date, checked to occur in its quote after case-folding and
normalisation, so it need not match the source's letter case. The phrase has its own evidence: a `source_span` (the source's
exact words) and an `evidence_link` with role `context`, found by the run that created the revision, possibly in another
segment than the fact's quote (3.9). `resolver_version` names the deterministic resolver
(`docs/EXTRACTION.md` section 7) that produced the dates, so a later resolver never silently changes a stored row.

**What the database does not check** (ADR-0017 lists both sides): that `anchor_date` equals the version's recorded document
date (there is no link between the two; the extract stage supplies the anchor), that `phrase` occurs in its evidence quote, or
that the dates follow from the phrase. It checks shape and consistency, not the correctness of the resolution.

**Corrected times are not designed here, and M6 did not build them.** ADR-0017 deferred human-corrected temporal evidence to M6.
M6 deferred it again, and the project owner confirmed the deferral on 2026-10-20 (ADR-0018, *Relationship with ADR-0017: correcting
a time*, decision D3 = iii; the ADR-0017 amendment, accepted the same day): a correction changes no time, `fact_temporal` is limited
by a check to revision 1, and a later revision has no time row of its own, so a reader takes the time of the latest revision that
has one (the extraction's). A wrong time has one remedy, rejecting the fact. The M5b constraints (one temporal row per fact,
evidence found by the run that created the revision, the four `basis` values) are untouched. No storage design for a corrected time
is chosen or promised: a milestone that needs one (M8's timeline is the likely one) must decide it in its own ADR or amendment and a
new forward migration.

**Implemented (M8).** `fact_temporal` is written for four kinds: the check on `fact_type` admits `observation`, `medication_statement`,
`procedure`, and `event`, and still refuses a condition. Nothing else about the table changed, and the resolver is unchanged
(ADR-0021). **M8 did not need a corrected time and did not design one** (decision D2 of ADR-0021, accepted 2026-10-22): the timeline
shows the time the extraction found, and a wrong time still has one remedy, rejecting the fact. **The timeline is a query**: dated facts (a
time placed by a stated date or by the recorded document date, with at least one bound) in the order of the start of their period, then
the undated ones in the order extracted, each undated fact with exactly one reason (`not_stated`, `unresolved`, `not_read`). The ordering
is one SQL query, `fact_repo.list_chronologically`, with its rules written beside it; nothing is stored.

### 3.9 `evidence_link`

**Purpose.** Connects a statement to what supports (or contradicts) it.

**Important fields.** id; the supported statement (a fact **or** an interpretation); the supporting item
(a `source_span` **or** another fact); role (`supports`, `contradicts`, `context`); created by run/user.
Fact-as-supporting-item exists only to support `inferred` facts (3.6); it is not built until a
milestone produces them.

**Relationships.** Many-to-many between statements and evidence. Physical design prefers explicit
foreign keys with a check that exactly one statement target and exactly one supporting target is set,
rather than a polymorphic `(type, id)` pair, so the database can enforce referential integrity.

**Lifecycle.** Append-only; a withdrawn link is marked, not deleted.

**Provenance.** Which run or user created the link. Links from AI output are created only after the
quote-in-source check passes.

**Verification.** A reviewer can confirm that the highlighted span truly supports the fact, as part of
verifying the fact.

**Implemented (M5a).** `evidence_link (id, fact_id, source_span_id, processing_run_id, role 'supports', created_at)`,
unique per (fact, span, run). The run that found the evidence is recorded on the link, so a second run that finds the
same fact adds its own link (corroboration) and creates no fact. Triggers require the span to lie in the parse that run
read (`extract` run -> its parent parse -> the span's segment) and the span's document to belong to the fact's subject.
The roles `refutes`, `context`, and links from interpretations are not built.

**Implemented (M5b).** The role `context` is used, and only as the evidence of a temporal phrase: a `context` link is named by
exactly one `fact_temporal` row of the same fact (a composite foreign key), was found by the run that created that
revision (a trigger), and may exist for no other purpose (a deferred check). A fact still needs at least one `supports` link
(a `context` link is not support). The unique key of a link now includes the role, because one span can both support a fact
and be its time. The roles `refutes` and links from interpretations are not built.

### 3.10 `ai_interpretation`

**Purpose.** AI-generated text built on evidence: answers to research questions, summaries. Always
labeled AI-generated. Never a fact.

**Important fields.** id; subject (nullable for cross-subject research); the question or task; the
generated text; structured claims list (each claim with its evidence links); grounding status per claim
(`supported`, `partially_supported`, `unsupported`); overall status (`answered`, `insufficient_evidence`,
`declined`); created by run.

**Relationships.** Has many evidence links; belongs to a processing run and AI invocation(s).

**Lifecycle.** Immutable once created; regenerating creates a new interpretation. May be rated or
annotated by a reviewer, which does not change its content.

**Provenance.** Full: model, prompt version, retrieved evidence set, validation result.

**Verification.** Reviewer feedback only. An interpretation's claims can be *converted* into proposed
facts only through the extraction path (validated, evidence-linked, unverified).

### 3.11 `information_gap`

**Purpose.** Makes **missing information** explicit: something expected or asked for that is absent.

**Important fields.** id; subject; what is missing (stated as a fact type and description); context
(e.g., "asked by research question Q", "expected in document type D"); status (open, resolved by a new
fact, acknowledged as not available); created by run/user.

**Relationships.** Optionally linked to the interpretation or run that surfaced it; resolved by
linking to a fact.

**Lifecycle.** Open → resolved/acknowledged.

**Provenance.** Which run or user recorded it. A gap states the *absence from the available
documents*, never a claim that the thing does not exist for the person.

### 3.12 `concept`, `terminology_system`, `concept_mapping`

**Purpose.** Standard meanings for normalization.

- `terminology_system`: a coding system (name, version, license note, source).
- `concept`: a code in a system (code, display text, status, version). Loaded from controlled
  sources; **not created by AI**.
- `concept_mapping`: links a fact (or its detail field) to a concept: method (`exact`, `rule`,
  `ai_suggested`, `human`), confidence, and a **verification state using the same vocabulary as facts**
  (`unverified`, `verified`, `corrected`, `rejected`). One vocabulary lets the verification module
  handle facts, mappings, and relations with one state machine.

**Lifecycle.** Systems/concepts are versioned reference data. Mappings follow the same
unverified → verified/corrected/rejected pattern as facts. Deterministic `exact` or `rule` mappings are
still `unverified` until a human decides; the method is shown so reviewers can triage.

**Provenance.** Mapping records method, run, and (for AI) invocation. The fact's original wording is
never replaced by the concept's display text.

**Rule.** A mapping may only reference a concept that exists in the loaded terminology. An AI-suggested
code that is not present is discarded and logged as a validation failure.

**Implemented (M7, [ADR-0020](adr/0020-terminology-and-normalization.md), written as Proposed 2026-10-20; [`TERMINOLOGY.md`](TERMINOLOGY.md)).**
Migration 0016. Smaller than the sketch above in one way (a mapping is not corrected, so its states are `unverified`, `verified`, and
`rejected`, and the method `human` does not exist) and one table larger (`concept_term`).
- `terminology_system (code, version, name, kind, license_note, content_hash, loaded_at)`, unique by `(code, version)`. `kind` is
  `local_sample` (codes invented for MedAtlas, standing for no standard) or `external_subset`. One row is one loaded version; a file
  with the same code and version and different content is refused, so loading is idempotent and a change is a new version.
- `concept (system, code, display, domain)` with `domain` in `condition`, `observation`, `substance`, `unit`; unique by `(system,
  code)`. Concepts are loaded from a file by a person and never created by a model.
- `concept_term (system, domain, normalized_term, concept, kind, term)`: a concept's display text, its code, and its listed
  synonyms, each with the form it is compared by (`terms.py`). The primary key is `(system, domain, normalized_term)`, so in one
  system and kind a normalized term names **one** concept and a match is never a choice. A foreign key carries the concept's system
  and domain, so a term cannot name a concept of another. The three reference tables refuse update and delete.
- `concept_mapping (fact, revision, field, concept, method, run, state, last decision)`. `field` is `condition_text`,
  `observation_name`, `observation_unit`, or `medication_substance`; two generated columns (the fact type and the concept's domain,
  both functions of the field) let **composite foreign keys** demand a revision of a fact of the field's kind, a concept of the
  field's domain, and a run of stage `normalize`. A trigger requires the run to be a normalization of the version the fact comes from.
  Unique by `(fact, revision, field)`: asking again is idempotent. `method` is `exact`, `rule`, or `ai_suggested`. A mapping may change
  only in `verification_state` and `last_decision_number` (a guard that compares whole rows, as for `fact`) and is never deleted.
  Its state follows its latest decision by the same composite foreign key and deferred check as a fact's; it starts `unverified`
  and `fact`'s rows are untouched. The fact's own wording stays in `fact_condition`, `fact_observation`, and
  `fact_medication_statement`; a mapping is read beside it by a read-only join, never copied into it, and **no fact response carries one**.
- Matching and the catalog a model is shown use **only the latest loaded version of each system**, so two versions cannot make every
  wording ambiguous. The comparison, the ambiguity rule, and the model's list are described in `TERMINOLOGY.md` and ADR-0020.
- A converted unit value is **not stored**: it is a pure function of the fact's stated number and the mapped UCUM unit, computed on
  reading (rule 6 of 3.6). It is read with what it was computed from (the stated number and the unit code), and it is not computed for a
  mapping that is `rejected`.
- A mapping stays attached to the revision it was made for (ADR-0020 D2): reads carry the fact's newest revision beside it, so an earlier
  one can be told from a current one. Because a mapping is unique per `(fact, revision, field)` and a rejected one is still a mapping, a
  wording whose mapping was rejected is not mapped again at that revision; a new revision of the fact is the way to a new mapping.

### 3.13 `verification_decision`

**Purpose.** An auditable human action on a fact, mapping, or document attribute.

**Important fields.** id; target (fact / concept mapping / other); decision (`verify`, `correct`,
`reject`, `reopen`); reviewer (`app_user`); timestamp; reason text; reference to the revision created
(for `correct`); the evidence the reviewer viewed (optional).

**Lifecycle.** Append-only. The current state of the fact is derived from, and must agree with, the
latest decision.

**Provenance.** Reviewer identity is mandatory even in single-user local development.

**Implemented (M6, ADR-0018).** `verification_decision (id, fact_id, decision_number, decision, from_state, to_state,
revision_number, reviewer_id, reason, decided_at)`, append-only (update and delete are refused). The target is a fact, by an
ordinary foreign key: a mapping target arrives with M7, by migration. A decision is **numbered per fact**, so "the latest" never
depends on a clock, and records the state it started from and the one it produced. The database holds the move table (only an
`unverified` fact is verified, corrected, or rejected; only a decided one is reopened, to `unverified`), requires a reason for a
`correct` and a `reject` (1 to 1,000 characters), requires a decision to start from the fact's current state, to be the next
number, and to concern the fact's current revision, and allows one correction per revision. `revision_number` names the revision
the decision is about: the current one, or for a correction the one it created. The evidence the reviewer viewed is not stored.
The reviewer is the local user until authentication exists (M19). **Reviewer feedback** is read from here: `python -m medatlas
review export` writes the facts a person settled as labelled cases to a new JSON file (no evaluation table is written; see
`docs/EVALUATION.md`).

**Implemented (M7).** The target of a decision is a fact **or a mapping**: `fact_id` and `concept_mapping_id` are both nullable and a
check (and the insert trigger) requires exactly one; `revision_number` is for a fact only. Numbering is per target (`UNIQUE
(concept_mapping_id, decision_number)`), a mapping decision starts from the mapping's state, and a mapping points at its latest
decision by the composite key `(id, last_decision_number, verification_state)` and a deferred check, as a fact does. A check refuses
the decision `correct` for a mapping: choosing another concept is not built (ADR-0020, D1), so a mapping is verified, rejected, or
reopened. The fact decisions of migration 0015 are unchanged and a populated 0015 database upgrades without changing a row
(`tests/db/test_terminology_upgrade.py`).

### 3.14 `processing_run`

**Purpose.** One execution of one pipeline stage (`parse`, `extract`, `normalize`, `chunk`, `embed`,
`answer`, `evaluate`; later `agent`, `import`, `infer`, added by the milestone that introduces them). Both the
job-queue record and the audit record.

**Important fields.** id; stage; target (document version, subject, question, dataset); status
(`queued`, `running`, `succeeded`, `failed`, `cancelled`); attempt number; component name and version
(parser version, pipeline version); queued/started/finished times; error class and sanitized message;
**validation summary** (counts accepted/rejected by validation stage); parent run (for chained stages).

**Relationships.** Has many `ai_invocation`. Referenced by segments, facts, concept mappings,
interpretations.

**Lifecycle.** Created `queued`, claimed by a worker, terminal state recorded. Never deleted.
Retries create new attempts linked to the same logical task.

**Provenance.** The anchor of "how was this produced". No medical text in error messages.

**Implemented (M3).** Only stage `parse` and the statuses `queued`, `running`, `succeeded`, and `failed` exist;
`cancelled`, `parent run`, and the validation summary arrive with the milestones that use them. The target is
the document version (`document_version_id`); other targets are added by migration when a stage needs them. A
run records its component as `component_name` and `component_version` (the parser and its version) and its
times as `queued_at`, `started_at`, `finished_at`. **The sanitized error is a code, not a message:**
`error_code` is one of a closed set (`source_unavailable`, `limit_exceeded`, `component_unavailable`,
`worker_lost`, `internal_error`) that the database enforces, so no text can be stored in it.

*Retry attempts* (the question left open here) are separate rows: attempt 1 has no predecessor and attempt *n*
names the failed attempt before it in `retry_of_run_id`, for the same document version. A new request for
work that failed is a new task, attempt 1. The database enforces: timestamps and the error code agree with the
status; the retry link agrees with the attempt number and the version; at most one queued, running, or
succeeded run exists per (stage, version, component name, component version); a run only moves
`queued -> running -> succeeded | failed`; a finished run and a run's identity never change; and no run is
deleted. See [ADR-0013](adr/0013-processing-runs-and-the-worker.md) (Accepted).

**Implemented (M5a).** Stage `extract` is added. A run of that stage records `parent_run_id` (the parse it read, a
`parse` run of the same version, composite foreign keys), `prompt_version_id`, `provider`, `model`, `heartbeat_at`, and
the validation summary `proposals_accepted`, `proposals_corroborated` (a subset of accepted), and `proposals_rejected`,
set together and only on a `succeeded` run. CHECK constraints require the model identity for `extract` and forbid it for
`parse`. The error codes added are `provider_unavailable`, `no_recorded_response`, `model_refused`, and
`model_output_invalid`. The guard trigger keeps the identity columns immutable and the heartbeat monotonic; the live-run
uniqueness includes parent, provider, and model, so the same extraction is one run while another model or parse is a
new one. The lease is measured from `coalesce(heartbeat_at, started_at)` (ADR-0013 amendment).

**Implemented (M5b).** The `extract` stage's component is now `extract_facts` (prompt `extract_facts` v1), so a new extraction of
a version that M5a extracted under `extract_conditions` is a new run beside the old one (the unique key of a live run
includes the component). No column, stage, or error code was added. A run queued under the old component and not yet started
fails `component_unavailable` and is asked for again.

**Implemented (M7).** Stage `normalize` is added (migration 0016). Like `extract` it names the prompt version, provider, and model it
used (the identity check now covers both stages) and it carries the validation summary; unlike `extract` it reads no parse, so it has
no parent run. Its component is `normalize_terms`, and the **component version carries a digest of the terminology in use and a digest of
the wordings the run would read** (`1-`, twelve hexadecimal digits, `-`, twelve more: 27 characters of the 32 the column allows), so the
same request with the same terminology and facts is one run, and a request after a system has been loaded, or after a fact was corrected or a
rejected one reopened, is a new one. The summary columns keep their names: `proposals_accepted` is the mappings it made, `proposals_corroborated`
those that already existed when it committed, and `proposals_rejected` the model's matches that were discarded; the rejections are in
`ai_invocation_rejection` by position and reason code (`unknown_item`, `duplicate_item`, `incomplete_concept`, `concept_not_found`).
No error code was added.

**Implemented (M11).** Stage `chunk` is added (migration 0019). It is deterministic: its component is `chunk_text` version `1`, it names no prompt, provider, or model (the identity check of 0016 already requires that for every stage but
`extract` and `normalize`), and, like `extract`, **it reads one parse and records it as its parent run** (`parent_run_id` is required for `extract` and `chunk` and forbidden for the other stages). Asking for the
same chunking (same parse, same chunker version) is one run; a newer parse or a newer chunker version is a new run beside the old. A uniqueness on `(id, parent_run_id)` lets a chunk name the run and the parse it read.

**Implemented (M12, migration 0020; [ADR-0025](adr/0025-semantic-and-hybrid-retrieval.md) D3, accepted in part 2026-11-02).** The database accepts the stage `embed`, and the code now creates such runs (see *Implemented (M12, S3)* below). An embed run **reads one `chunk` run and records it as its parent**, and it **names a provider and a model but no prompt**: the identity check of 0016 is replaced by one that states three shapes by stage (extract and normalize: prompt, provider, and model together; embed: provider and model, no prompt; every other stage: none). `parent_stage`, the generated column that lets a foreign key demand a parent of the right stage, is now `'chunk'` for an `embed` run and `'parse'` for the other stages that have a parent; it was changed by dropping and re-creating the column and its foreign key in the one migration transaction (the foreign key is now `processing_run_parent_stage_fk`, no longer "a parse"), so every existing value is unchanged, the table is rewritten, `ACCESS EXCLUSIVE` is held while it is, and the column moves to the end of the table. A uniqueness on `(id, model)` lets an embedding name its run and the model the run used. The live-run uniqueness, the guard trigger, and the error codes are unchanged, so the database does not stop two live embed runs that differ only in their component version; what makes a second writer fail is the uniqueness of `embedding` (3.16). The component name and version, the provider, and the model that the embed stage records are decisions of ADR-0025 (P-05, P-06: Proposed) and are not enforced here beyond the patterns every run already obeys. Verified on PostgreSQL 18.4 only.

**Implemented (M12, S3; [ADR-0025](adr/0025-semantic-and-hybrid-retrieval.md) D3 and [ADR-0014](adr/0014-ai-provider-interface-and-invocation-recording.md) amendment items 3 to 6, accepted 2026-11-02).** An `embed` run is queued by `POST /api/v1/documents/{document_id}/versions/{version_id}/embed` (`409 subject_required`, `409 chunk_required`) for the version's latest successful `chunk` run, with component `embed_chunks` version `1`, the embedder's provider (`fake-embedding`) and model (`fake-char-pattern@1`), and no prompt. **Its identity differs from the other stages' on purpose (P-21b, accepted):** a run that is queued, running, or succeeded for the same version, chunk run, and model is returned whatever its component or its version, so a change of the stage's code alone never causes a new run; a failed run does not count. The worker runs it in two phases: `prepare` reads the chunks and asks the embedder in batches of at most 64 texts (P-07, accepted), calling the heartbeat before each batch and refusing to call while a transaction is open; every reply must pass the accepted checks (one vector per text, the run's model, a dimension of at least 1 that every vector has, finite numbers, no all-zero vector, a `math.hypot` norm that is finite and in [1e-100, 1e100] (P-14, decided 2026-11-02), one dimension across the batches), else the run fails `model_output_invalid` and is tried again, up to the worker's three attempts. `commit`, in the worker's transaction, locks the document, checks that its subject is the one `prepare` saw (else `source_unavailable`), and stores one embedding per chunk; a failure leaves no row. A chunk run with no chunks gives a succeeded run with no rows (P-21a, accepted). A run of a component, provider, or model the code does not have fails `component_unavailable`. A failed call is `provider_unavailable` (retryable unless the provider refused the credential or the request) or `no_recorded_response`. **No `ai_invocation` is written** (item 6): the run and the rows are the provenance.

### 3.15 `ai_invocation` and `prompt_version`

**Purpose.** Record every model call, and the exact prompt used.

`ai_invocation` fields: id; processing run; provider name; model identifier (as reported); parameters
(temperature etc.); `prompt_version`; input reference (an **opaque list of ids supplied by the calling
module**, such as the segment ids it included, plus a hash of the full rendered input; the `ai` module
does not interpret them); token counts and latency; **outcome** (`ok`, `unparseable`, `schema_invalid`,
`domain_invalid`, `provider_error`) with **validation details** (layer, reason codes, and proposal
indices; never copies of document or model text); `payload_state` (`retained` or `purged`); created_at.

`ai_invocation_payload` (separate table, at most one row per invocation): the **raw model output**,
`purged_at`, and the **rendered input only when full capture was explicitly enabled for that run**.
Keeping sensitive text in its own table keeps invocation metadata safe to query and makes access control
and purging simple.

`prompt_version` fields: name; version; content hash; the template text snapshot; output schema
reference; created_at. Immutable; a changed prompt is a new version.

Outcomes up to `schema_invalid` are determined by the `ai` module; `domain_invalid` and similar
rejections are **reported to the recorder by the calling module** (which owns domain validation), so
`ai` stays free of medical logic.

**Rule.** Every `ai_extracted` fact can be traced to a prompt version and model through its
`processing_run`. For `extract`, `normalize`, `answer`, and `infer` runs, **one run uses one model and one
prompt version**; a different model or prompt means a new run. Run-level references are therefore enough
to answer "which model and prompt produced this".

**Retention of model input and output (ADR-0003 amendment).** Four kinds of content are kept distinct:

| Category | What it is | Where and how it is kept | Role |
|---|---|---|---|
| Source medical content | Documents, versions, segments | `document_version` bytes and `segment` rows; immutable, retained | Authoritative |
| Model input | The rendered prompt: template plus selected source text (plus the question and retrieved evidence for research) | **Not stored by default.** Reproducible from the prompt version, the opaque input ids, the selector's component version, and immutable segments; the stored hash proves the reproduction matches. Full capture is an explicit per-run opt-in (debugging or recording evaluation fixtures), stored in the payload table | Derived, non-authoritative |
| Model output (raw) | Exactly what the provider returned, including unparseable or refused output | `ai_invocation_payload.raw_output` | Untrusted; evidence for debugging, evaluation, and audit of what the model said. **Never a data source** |
| Extracted trusted facts | Validated facts, spans, evidence links, mappings, interpretations | Their own tables | Authoritative downstream |

1. **Downstream data references the run, never the payload.** No foreign key from `fact`, `source_span`,
   `evidence_link`, `concept_mapping`, or `ai_interpretation` points to `ai_invocation_payload`. A fact
   must remain valid and fully explainable (quote snapshot, span, run, prompt, model) with the payload purged.
2. **Raw output is internal-only.** It appears in no API response type. No HTTP endpoint exposes payloads
   before the access-control milestone; developers inspect them with a command or SQL (synthetic data
   only). After that milestone, only a dedicated, role-protected, audited endpoint may.
3. **No duplication elsewhere.** Validation details, logs, error messages, metrics, and evaluation
   results carry ids, codes, and counts, not text. Replay fixtures for evaluation are deliberate synthetic
   fixture files, not retained payloads.
4. **Retention.** While data is synthetic, payloads are retained by default (needed for evaluation and
   debugging). Purging is always supported: a retention window setting (days; unset means keep) and a purge
   command that clears `raw_output` and any captured input, sets `purged_at`, and leaves invocation
   metadata untouched. Purging must never invalidate trusted data (tested). Any environment holding
   non-synthetic data must set a finite window and is governed by its own security and privacy decision,
   which is out of scope (PROJECT.md §7).

**Implemented (M9, [ADR-0022](adr/0022-provenance-explorer-and-integrity-checks.md), Accepted).** Rule 2 is about the *payload*; a *record* of a call is metadata (the
paragraph above: "safe to query"), and the provenance view of a fact shows such a record for the calls that were given a passage the fact cites: id, attempt, the retry
link, outcome, reason codes, token counts, latency, time, and `payload_state`, never a payload, a captured input, a hash, the opaque input ids, or a prompt's text. The project owner approved
this on 2026-10-22 and a contract test pins it (two field names, one schema). Which call *produced* a fact is not recorded (`input_ids` records what a call was given), so the view says
which calls were given the cited segment and never that one produced the fact. `payload_state` agreeing with the payload row is now checked (`state.payload`), which **detects** a mismatch after it exists and prevents none at write time. **The database does not enforce it, and ADR-0014 already recorded that**
(its Consequences: the agreement is kept by the recorder and the purge). The flag has three values and a payload row is absent, kept, or purged: of the nine pairs, `state.payload` accepts three (`none` with no row, `retained` with a kept row, `purged` with a purged row), and by inspection of
the guards of migration 0008 the database accepts all six others (no later migration touches the two tables or the flag). A committed M4 test, written for the flag's guard and not for this rule, inserts a `retained` call with no
payload row and moves its flag to `purged`; it shows only that those two statements were accepted from the test role (`retained` with no row, then `purged` with no row), and the other four pairs rest on inspection. A temporary probe run
during M9 was not retained. No migration was written, and the hardening is deferred (ADR-0022, D5 and its *Amendments* of 2026-10-23: a residual risk accepted for the M9 scope while the `ai` recorder
and purge remain the only writers of call records and payloads).
5. Failed outputs (unparseable, refused, schema-invalid) are kept as payloads under the same policy;
   they are the debugging evidence.

**Implemented (M4).** Built as `prompt_version`, `ai_invocation`, and `ai_invocation_payload` (migration `0008_ai`),
with these refinements of the description above:

- *Run link (M5a).* `ai_invocation.processing_run_id` is nullable: a call made by a stage names its run (a composite
  foreign key requires the run to use the same prompt version, a trigger requires the same provider); a call made by the
  developer evaluation command has none. This closes the link the roadmap's clarification of 2026-10-13 assigned to M5a.
- *`domain_invalid` and rejections (M5a).* A reply that passes the schema but has proposals the owning module rejected
  has outcome `domain_invalid`, and the table `ai_invocation_rejection (invocation_id, proposal_index, layer
  'evidence'|'domain', reason_code)` records each rejected proposal by position and code, never its words. It is
  immutable, and a deferred trigger requires a `domain_invalid` invocation to have at least one rejection. A
  `domain_invalid` call is not retried.
- *Outcomes* are `ok`, `unparseable`, `schema_invalid`, `refused`, `output_too_large`, and `provider_error`.
  `refused` (the model declined) and `output_too_large` (the reply exceeded the size limit and its text was not kept)
  are additions; `domain_invalid` was added in M5a (above). *Validation details* are
  `reason_codes`: short codes of type `ai_reason_code`, a database domain checked on every element of the array, so
  no text fits in them. For `schema_invalid` they are pydantic error types; for `provider_error`, the failure code.
  A successful call has no codes and a failed one has at least one.
- *Attempts.* Each model call is its own row. `attempt` is 1 for a first call; a retry names the call before it
  (`retry_of_invocation_id`, same prompt version, at most one retry per call) and has `attempt` > 1. At most three
  calls are made for one question.
- *Columns.* `provider` and `model` are checked to be names. Parameters are `temperature` and `max_output_tokens`
  (columns, not JSONB). `input_ids` is a `uuid[]` of opaque ids the caller supplies. There are `input_hash`,
  `output_hash`, and `output_chars` (the hash and length of the sanitised reply, set whenever there is one),
  `input_tokens`, `output_tokens`, `latency_ms`, and `created_at`.
- *`payload_state`* has three values: `retained`, `purged`, and `none` (nothing was kept: no reply, an oversized one,
  or a refusal without words). It moves only `retained -> purged`; the invocation row is otherwise immutable, and
  never deleted. `ai_invocation_payload` holds `raw_output`, `captured_input`, and `purged_at`; the database
  refuses a purged payload that holds text, a kept payload that holds none, any delete, and any update that is not the
  one-time purge. That the invocation's `payload_state` agrees with its payload row is kept by the recorder and the
  purge, and tested, not enforced by a constraint.
- *`prompt_version`* stores `output_schema` as canonical JSON **text**, not JSONB: it is a hashed snapshot that is
  never queried, so the JSONB allowlist (section 4) is unchanged. The `content_hash` covers the template and the
  schema; name and version do not change it.
- Stored model text is valid UTF-8 without NUL characters (a NUL is replaced by U+FFFD before hashing and storing),
  because the reply is untrusted and PostgreSQL text cannot hold it.

### 3.16 `text_chunk` (M11) and `embedding` (M12)

**Purpose.** Retrieval units and their vectors.

- `text_chunk`: derived from segments of a specific parse; stores the text, the segment and offsets it
  covers, so any retrieved chunk maps back to a place in a document version (and to `source_span`s, which are
  also ranges of a segment).
- `embedding` (**M12: the table exists since migration 0020 and the `embed` stage writes it; nothing reads it yet**): chunk; model identifier and version; dimension; vector. Unique per (chunk, model).

**Lifecycle.** Derived data: can be rebuilt. A chunk is immutable. A new chunker version, or a new parse, makes a new `chunk` run and new chunks beside the old; search reads the chunks of each version's latest
succeeded `chunk` run. Changing the embedding model creates new embeddings; old ones are retained until retired.

**Provenance.** The `chunk` run that produced it (component and version, parse read, time). Search results always carry chunk → segment → document
version, so retrieval cannot return text without a location.

**Implemented (M11, [ADR-0024](adr/0024-keyword-search-and-text-chunks.md), accepted 2026-10-24; migration 0019).** `text_chunk` holds: `id`; `processing_run_id` (a `chunk` run, through the generated `run_stage` column and a composite
foreign key); `document_version_id` (the version that run read, a composite foreign key); `parse_run_id` (the parse that run read, a composite foreign key to the run's parent); `segment_id` (a segment *of that parse*, a
composite foreign key); `start_offset` and `end_offset` (characters, that is Unicode code points, from 0; the end is exclusive); `text` (1 to 4,000 characters, exactly the segment's text at those offsets); `tsv` (a generated
`tsvector` of `text` under the `simple` configuration, with a GIN index); `created_at`. The database enforces that the range is not empty and as long as the text, that one run never makes the same range of a
segment twice, that the text **is** the segment's text at the offsets (a trigger, the rule a source span's quote already obeys), and that a chunk is never updated or deleted. The chunker cuts a segment longer than 2,000
characters into consecutive pieces and drops pieces of only white space; a shorter segment is one chunk. The chunk's text is **not** a normalized form: it is the document's text, so the "do not discard source
information" rule is untouched.

**The words of a fact are indexed in place, not copied.** Five GIN expression indexes, one on each typed fact table (`fact_condition`, `fact_observation`, `fact_medication_statement`, `fact_procedure`, `fact_event`), cover
the typed words a search matches (ADR-0024, D4): the condition's, procedure's, and event's text, an observation's name, value, unit, reference range, and flag, and a medication statement's substance, dose, route, frequency,
and status text. Which revision is current is decided when a query runs (typed rows are never updated), so no column is added to a fact table, and an earlier revision's words, an evidence quote, a time, and a concept
mapping are never matched.

**Implemented (M12, [ADR-0025](adr/0025-semantic-and-hybrid-retrieval.md) D1, accepted in part 2026-11-02; migration 0020).** `embedding` holds: `id`; `text_chunk_id`; `chunk_run_id` (the `chunk` run the chunk belongs to, repeated so a foreign key can name it); `processing_run_id` (the `embed` run, through the generated `run_stage` column and a composite foreign key); `model` (one string, the versioned identifier, for example `fake-char-pattern@1`; a composite foreign key makes it the run's model); `dimension`; `vector` (`double precision[]`; there is no vector type, extension, or index); `created_at`. The database enforces: one embedding per (chunk, model); that the chunk belongs to `chunk_run_id` and that this is the embed run's parent (so the embedding is of the same document version as its run); that the vector is not NULL, is one-dimensional with lower bound 1, has as many elements as `dimension`, has no NULL, NaN, or infinite element, and is not all zero (each rule is a separate named CHECK whose expression is total: true or false, never NULL and never an error, tested on empty, NULL, multi-dimensional, and shifted arrays, NaN, infinities, and negative zero); and that a row is never updated or deleted (not proof against a superuser, a session in the replica role, or `TRUNCATE`). **The database does no arithmetic on a vector, so a vector whose norm would overflow is accepted by it; the norm is checked by application code (ADR-0025 D4: unresolved, P-14).** **Not enforced, because it is not accepted:** bounds on `dimension` (P-08), so only "at least one element" holds; and any index beyond the uniqueness. A vector's correspondence to its chunk's text can be neither enforced nor checked (ADR-0025 D1). **The `embed` stage writes it (M12, S3).** One row per chunk of the chunk run the embed run read, in the transaction in which the run is marked succeeded; the vector is exactly what the embedder returned after the accepted checks (for the fake, whole numbers, never scaled: ADR-0025 D2). Reassigning a document that has a succeeded embed run, even one with no rows, is refused with `409 document_has_embeddings`, and that reason is given before `document_has_chunks` (D12). Embeddings of earlier models and of earlier chunk runs stay beside the new ones; nothing retires them (SD-12). Nothing reads the table yet: retrieval is a later slice.

### 3.17 `synthetic_batch`

**Purpose.** Provenance for synthetic data: generator name/version, random seed, parameters, creation
time, and whether it is intended as **evaluation ground truth**.

**Rule.** Ground truth (the "correct" facts a generator intended) is stored in evaluation tables,
never in `fact`. A pipeline under test cannot read its own answer key.

**Implemented (M2).** Only `label` (unique) and `source` (`hand_authored`) exist, for the checked-in fixtures
loaded by `make seed`. The generator, seed, parameters, and ground-truth flag arrive with M10.

**Implemented (M10).** A batch is `hand_authored` or `generated` (migration 0018). A generated batch records `generator` and `generator_version` (`template`, 1), the `seed`, its parameters
(`subject_count`, `documents_per_subject`, `noise_level`, explicit columns, not JSONB), its `purpose` (`research` or `evaluation`), and `dataset_hash`, the SHA-256 of the answer key it was made with. **The roadmap's
"ground-truth flag" is `purpose = 'evaluation'`**: the subjects of a ground-truth batch are evaluation subjects. The database checks that a batch is either hand-authored (none of those columns, and for
research) or generated (all of them, in range), refuses a second batch of the same generator, version, seed, and parameters, and never updates or deletes a batch. **The answer key is not stored** (ADR-0023,
D1): it is a golden file, a pure function of the generator, its version, the seed, and the parameters, written by `python -m medatlas synthetic dataset`, and the batch holds only its hash. No table holds
expected output and none that a pipeline reads can point to one; a test inspects the schema. The tables the rule above names ("evaluation tables") are not built, and their design (an expected-output
representation, label provenance, immutable versions) stays with M17 (ADR-0018).

### 3.18 Evaluation entities

`eval_dataset` (name, version, description, synthetic batch), `eval_case` (input reference: a document
version or question; expected output: expected facts/answers/citations; tags such as adversarial),
`eval_run` (the pipeline/model/prompt versions under test, timestamps), `eval_result` (case, outcome,
metrics, diffs, links to produced facts or interpretations).

Evaluation runs write production-shaped output into an **isolated evaluation namespace** (separate
subjects flagged for evaluation) so evaluation never contaminates real research data views.

**Implemented (M10).** The namespace is the `evaluation` purpose of `subject` (3.1). The answer keys of generated datasets are golden files (`backend/fixtures/evaluation/synthetic-*.json`), read by the golden
evaluation and by nothing a pipeline runs; they are not in `eval_case` (which still has no expected output). Two committed datasets exist (seed 1, 6 subjects of 4 documents, noise levels 0 and 3).

**Implemented (M4).** Built as `eval_dataset`, `eval_case`, `eval_run`, and `eval_result` (migration `0009_evaluation`),
smaller than described above:

- `eval_dataset` has a name, version, description, a `content_hash`, and a mandatory `is_synthetic` (a check, as on
  subjects and documents). There is no link to `synthetic_batch`: nothing generates the toy dataset. A dataset and
  its cases never change; changed content is a new version, and loading a file whose content differs from the stored
  version is refused.
- `eval_case` has a stable `case_key` and the input text. **There is no expected output**: M4 scores the form of
  answers and has no answer key. M5a's golden set (`extraction-golden-v1.json`) lives in a fixtures file, not in
  these tables, and is read only by the evaluation, never by a pipeline (docs/EXTRACTION.md). There are no tags yet.
- `eval_run` names the dataset, the prompt version under test, and the provider, with a start time and a finish time
  set once (empty if the run was cut short). The model is not on the run: it is reported per call.
- `eval_result` is one row per case per run and holds the final outcome and the attempt count. Composite foreign
  keys make the database refuse a result whose case is not in the run's dataset, whose call used a different prompt
  version than the run's, or whose outcome or attempt count differs from the call's. Results hold identifiers and
  codes, never text. No `experiment` table (M20), and no evaluation namespace of subjects: the toy dataset
  contains no subjects.

### 3.18a Entities introduced by later milestones (sketch only)

Named here so provenance rules are not forgotten; full design happens at their milestones.

| Entity | Milestone | Must carry |
|---|---|---|
| `interpretation claim` (rows under `ai_interpretation`) | M13 | claim text, per-claim grounding status, evidence links; owned by `research` |
| `fact_relation` | M14 (temporal kinds M15) | source and target fact, relation kind, origin, verification state (same vocabulary as facts), certainty, evidence link to a source span, creating run. A relation must be **stated in the source**, never filled from world knowledge |
| agent step / tool-call record | M16 | parent `processing_run`, tool name, validated arguments, result ids and sizes (not text), stop reason |
| `experiment` | M20 | configuration snapshot, dataset, linked `eval_run`s; runs only on evaluation data |
| external identifier mapping | M18 | source system, external id, internal fact; imported facts keep `origin = imported` and an import run |

### 3.19 `app_user` and `audit_event`

**`app_user`**: minimal identity for reviewers/uploaders: id, display name, role (when introduced).
Needed from the first verification feature; a seeded local user suffices initially.

**Implemented (M2).** `app_user` has `id`, `display_name`, and `created_at`, and holds one row, seeded by the
migration with a fixed id that `platform/actor.py` resolves for every request until authentication exists.
Versions and assignments record that user as the actor (`ingested_by`, `assigned_by`).

**`audit_event`**: append-only record of security-relevant actions (access to raw model output, exports,
role changes). Introduced with authentication; not required earlier.

---

## 4. Cross-Cutting Rules

1. **Evidence required.** `ai_extracted` and `rule_extracted` facts must have an evidence link to a
   `source_span`; a fact with no locatable source is rejected during domain validation. `inferred` facts
   must link to at least one supporting fact (3.6).
2. **Quote integrity.** `source_span.quote == substring(segment.text, start, end)`. Enforced by
   application code at write time and re-checked by a data-integrity test/verification query. *(M9: the database also refuses a
   span whose quote differs at insert, and `python -m medatlas integrity check` re-checks every span, check `quote.span_text`.)*
3. **No silent promotion.** No code path transitions a fact to `verified` or `corrected` without a
   `verification_decision` row. *(Enforced by the database since M6: a decided state is tied to its decision by a foreign
   key, and a test tries every route.)*
4. **Default views are conservative.** Default queries and UI exclude `rejected` facts and clearly mark
   `unverified`, `hedged`, and `inferred` ones. *(M6: the facts of a version leave out rejected facts unless
   `include_rejected` is set; the review lists and a read by id show them. M7: the mappings of a version leave out rejected mappings
   and those of rejected facts the same way. M10: the subject, document, and review lists leave out evaluation subjects' records unless asked, 3.1.)*
5. **State combinations** are constrained. For example `rejected` cannot also be the current revision
   of a `verified` fact; `human_entered` facts start `unverified` and are verified only by a user other
   than `entered_by` (3.6).
6. **Time zones and precision.** Timestamps in UTC; clinical dates carry precision, never fake
   midnight values.
7. **Privacy of derived stores.** Segments, raw model output (and any captured input), chunks, and embeddings
   contain medical text derived from documents and are treated with the same sensitivity as the
   documents themselves. Retention rules are in 3.15.
8. **JSONB allowlist.** `ai_invocation_payload.raw_output`, provider-specific response metadata, and
   `processing_run` component settings. Nothing else, without a documented reason.
9. **Origin is immutable.** No operation changes a fact's origin; inferred facts never become source facts.

---

## 5. Lifecycle Summary

```text
Document subject:  unassigned ─(assign)▶ assigned ─(reassign, only before derived data exists)▶ assigned
Document version:  ingested ─(immutable)
Segments:          written by parse run ─(immutable; superseded by newer parse runs)
Chunk:             written by a chunk run ─(immutable; superseded by the chunks of a later chunk run)
Fact:              (validated proposal) ─▶ unverified ─▶ verified | corrected | rejected   (revisions append)
Mapping/relation:  unverified ─▶ verified | corrected | rejected   (same vocabulary as facts; M7's mapping is never `corrected`)
Any reviewed item: verified | corrected | rejected ─(reopen)─▶ unverified
Interpretation:    generated ─(immutable)
Information gap:   open ─▶ resolved | acknowledged
Processing run:    queued ─▶ running ─▶ succeeded | failed | cancelled
```

---

## 6. Deferred / Open Items

- `verification_decision.target` can point at several entity kinds; use separate nullable FKs with a
  check (as for `evidence_link`) rather than a polymorphic pair. (M6 built the fact target only, as a plain foreign key; **M7 added
  the mapping target by migration 0016, exactly so**; M14's relations will add theirs.)
- `information_gap.subject` is required but a cross-subject research question has no single subject;
  allow a null subject linked to the interpretation instead.
- Exact schema of typed fact detail and revision storage (fact milestone). **M8 left, deferred and not designed:** a body site on a
  procedure, an event kind and a location on an event, and a time on a condition (onset); and a corrected time is still not designed
  (ADR-0021 D1 to D3).
- Automatic subject suggestion for unassigned documents, and a "move and re-derive" workflow for wrongly
  assigned documents (both unscheduled; see 3.2a).
- Whether verification of document-level attributes uses `verification_decision` or `audit_event`.
- Which real coding systems are loaded beyond the local sample and the unit subset (M7 chose none; ADR-0020, D5).
- **Integrity rules only code holds (reported by M9's checks; no schema was changed; hardening deferred on 2026-10-23, ADR-0022 D5 and its *Amendments*).** None of these is enforced by the database, and the checks only
  **detect** a breach after it exists; they prevent none at write time. They are accepted as residual risks for the M9 scope while the existing write paths remain the only supported ones (the extract stage's commit for facts,
  revisions, and evidence; the `ai` recorder and purge for call records and payloads), and the decision must be revisited before a second fact-writing path is introduced.
  (1) `ai_invocation.payload_state` can disagree with its payload row (`state.payload`); ADR-0014 already recorded this, and six of the nine pairs of flag and row are inconsistent, all accepted by the guards of migration 0008 (see 3.15).
  (2) A `source_span` that no evidence link cites can be inserted (`references.unused_span`): by inspection, migrations 0012 to 0017 have no constraint that requires a citing link; the committed breakage test inserts the span in
  replica mode, so it does not show that an insert by the application's role succeeds. A temporary probe run during M9 was not retained and is not relied on.
  (3) From reading migrations 0012 to 0017 (not exercised): the database does not require that a fact's producing run is a *succeeded* run (`completeness.fact_producer`), that revision 1 was written by the fact's own
  producing run (`completeness.first_revision`), or that the `supports` evidence was found by the producing run and not only by a later run (`completeness.fact_support`). A future fix for the first cannot be an insert-time
  check, because the facts are written before the worker marks the run `succeeded` in the same transaction; it would have to be validated at commit, for example by a `DEFERRABLE INITIALLY DEFERRED` constraint trigger. That is a
  proposal for design review, not designed, tested, or implemented.
  (4) Whether a call recorded for a run was given the segment the run's evidence cites (`completeness.evidence_call`) is not enforced. The call and its record are committed during the stage's prepare phase and the facts and
  evidence are written afterwards, so a check at evidence insertion is technically feasible; it is not proposed, because `ai_invocation.input_ids` is opaque to the `ai` module (reading it as segment ids would encode an
  extraction-specific convention in the database) and a trigger would couple fact persistence to the `ai` module's table. `evidence_call` stays detection.
- **Expected output in evaluation tables (M17).** M10 stored the answer keys of generated data as files (3.17); the tables the roadmap names for them, with an expected-output representation, label provenance, and
  immutable dataset versions, are still to design (ADR-0018 listed the questions), together with a loader for the files and for reviewer feedback.
- Knowledge graph representation: begins as relational edges derived from facts and evidence; a
  dedicated store requires an ADR.
- Retention and deletion policy for derived chunks and embeddings (rebuildable; raw model I/O is decided
  in 3.15).
- Multi-user roles and per-subject access control.
- Medical entity "mentions" as a separate span-level layer beneath facts (candidate; add only if
  extraction quality work needs it).
