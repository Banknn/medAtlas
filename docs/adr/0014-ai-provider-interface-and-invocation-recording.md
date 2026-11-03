# ADR-0014: The AI provider interface, prompt registry, invocation recording, and evaluation harness

**Status:** Accepted (2026-10-13, confirmed by the project owner). Written as Proposed in M4. The project owner accepted
it on the condition that it record the conflict with ADR-0013's worker-handler contract and the design constraint
that places on M5a; both are recorded below (the last decision, and the matching consequence), and the decisions
themselves were not changed. **An amendment dated 2026-10-25 (M12, embeddings) was written as Proposed and was accepted in part by the project owner on 2026-10-26 (items 1, 2, 5, and 7 of its *Decision*; items 3, 4, and 6 and the effects on other documents are still Proposed);** see *Amendments*. **On 2026-11-02 the owner also accepted item 3 in part, items 4 and 6 as revised, the *Effects* row, and P-07; see the *Acceptance record (2026-11-02)* of the amendment. Later the same day the owner decided P-14, which defines check (f): see the *Acceptance record (2026-11-02, later)*.** The decisions above are not edited by it.

## Context
AGENTS.md section 8 treats all model output as untrusted and requires providers to be replaceable.
AI-ARCHITECTURE sections 3 to 6, 10, and 13 describe the layer that makes that true, and ADR-0003 fixes the trust
boundary. M4 is the first milestone that builds it, before any medical prompt exists, so that M5a's
extraction is measured and traceable from its first call. The roadmap lists a "provider ADR" among M4's
deliverables and allows a real provider adapter only if an ADR selects one; AI-ARCHITECTURE section 14 expected the
provider decision at the first extraction milestone. The decisions below are made once, here, because every later
AI capability (extraction, normalization, answering, the agent) reuses them.

## Decision
- **A narrow interface of our own.** `ai/type/provider.py` defines a `Provider` protocol with one operation,
  `generate_structured(request) -> Completion | Refusal | ProviderFailure`, plus a name and declared capabilities
  (`structured_output`, `embeddings`). Requests and results are plain dataclasses; no SDK type crosses the boundary.
  Expected problems are *returned* as typed results, not raised. Adapters live in `ai/client/`; no service or
  controller imports them (a test checks this), so the entry point and tests choose the adapter.
- **No real provider is selected in M4.** There is no adapter for a hosted model, no SDK dependency, and no
  AI framework. Choosing a provider, a model, and a framework is a significant technology decision; it is left to an
  ADR at M5a, the first milestone that needs a real answer. M4 ships two offline providers: the **fake** (scripted in
  a test, keyed by the SHA-256 of the rendered input) and the **replay** (answers from a checked-in file of recorded
  synthetic interactions, keyed the same way). An input with no answer gets `no_recorded_response`, never an
  invented one.
- **Embeddings are declared, not built.** The capability flag exists and both providers say `false`. There is no
  `embed` method until M12, which will add it by amendment.
- **Model output is untrusted text, checked in layers, with no rescue.** The helper (`structured_output.generate`)
  treats a reply as: not given (`provider_error`, or `refused`), too large (`output_too_large`, text not kept), not
  JSON (`unparseable`), JSON that does not match the output model exactly (`schema_invalid`), or `ok`. Validation is
  pydantic in strict mode against a model that must forbid extra fields. Code fences are not stripped, broken JSON is
  not repaired, and types are not coerced. `domain_invalid` is not an outcome yet: the module that owns domain
  rules (M5a's `extraction`) reports it by migration.
- **Records hold codes, never text.** The reasons for a failure are pydantic error *types* (`missing`,
  `extra_forbidden`, ...), stored as `ai_reason_code` values, a database domain whose pattern is checked on every
  array element. Locations are never recorded, because a location can be a key the model invented.
- **Bounded retry with codes only.** A reply that is unparseable or schema-invalid is asked for again once
  (default two calls in all, never more than three), with the codes of the problem appended to the input and never
  the model's words. Refusals, provider errors, and oversized replies are not retried.
- **Prompts are immutable versions.** A module writes a `PromptDefinition` (template with `$name` placeholders and an
  output model). The first use stores a `prompt_version` (template, output schema as canonical JSON text, SHA-256).
  The same name and version with different content raises `PromptChangedError`; the database also refuses edits and
  deletes. The schema is stored as `text`, not JSONB, because it is a hashed snapshot that is never queried.
- **One invocation per attempt, recorded on its own.** Each model call is an `ai_invocation` (provider, reported
  model, parameters, attempt and the invocation it retries, opaque input ids, input hash, output hash and length,
  tokens, latency, outcome, reason codes, payload state). It is written in a transaction of its own, so it survives
  the rollback of the work that asked for it, and **the model is never called inside a database transaction**.
- **Sensitive text lives in one table.** `ai_invocation_payload` holds the raw output and, only when the caller
  switches capture on, the rendered input. Nothing points at it, so purging never invalidates anything. Text is made
  safe to store first (valid UTF-8, no NUL). A payload is only ever purged, once: `purge` clears the text and sets
  `purged_at`, and the invocation's `payload_state` moves `retained -> purged`. `payload_state` has a third value,
  `none`, for calls with nothing to keep. The retention window is `MEDATLAS_AI_PAYLOAD_RETENTION_DAYS` (unset keeps
  everything) and is applied by the `ai purge` command.
- **Invocations are not linked to a `processing_run` in M4.** A run requires a document version, and M4 makes calls
  only from a developer command that has none. Linking would mean reshaping the M3 table for a stage nothing runs.
  Evaluation results link to invocations instead. M5a, which makes the first call from a stage, adds
  `processing_run_id` by migration. This refines DATA-MODEL 3.15, which describes the destination.
- **Evaluation is a synchronous developer command, scoring form only.** `eval run` loads a versioned, immutable,
  synthetic dataset from a file, runs the non-medical smoke task over recorded answers, and records an `eval_run`
  with one `eval_result` per case. A result repeats its call's outcome and attempt count, and composite foreign keys
  make the database refuse a result that disagrees with the call, the run's prompt version, or the run's dataset.
  It scores parse rate and schema-validity rate. There is no answer key yet (accuracy arrives with M5a's golden
  set), no regression gate (M17), and no API or screen.
- **Design constraint for M5a: model calls stay outside database transactions, and the conflict with ADR-0013 must be
  resolved first.** ADR-0013 defines a stage handler as `Callable[[Connection, ProcessingRun], None]`, which the
  worker calls *inside* the transaction in which it then marks the run `succeeded`, so that a stage's output and its
  success commit together (`processing/service/worker_service.py`). A handler that called a model from there would
  hold a transaction open for the whole call, which this ADR forbids. There is no conflict in code today, because M4
  has no model-backed stage; M5a's `extract` would be the first. This is binding on M5a and on every later
  model-backed stage (normalize, answer, infer, the agent):
  1. **The rule is not relaxed.** A model call is never made while a database transaction is open, in the worker, in a
     handler, or anywhere else. Neither M5a's convenience nor the length of a call changes that; only a new ADR that
     supersedes this decision could.
  2. **M5a designs and tests the resolution before implementing any model-backed stage.** The resolution is recorded
     as an amendment to ADR-0013 (or a superseding ADR) and accepted by the project owner before the stage ships.
     One possible shape, not decided here: a stage with a phase that runs outside any transaction (select input,
     call the model, validate, keep the proposals in memory) and a phase that persists them and marks the run
     `succeeded` in a single transaction.
  3. **Whatever is chosen keeps ADR-0013's guarantees:** a stage's output and its `succeeded` status are committed
     together or not at all; a failure leaves no partial output; a worker that was given up on cannot commit; and
     the invocation records survive a failure (they are written in their own transactions).
  4. **It deals with the run lease.** ADR-0013's fixed 10-minute lease was sized for stages that take seconds; a
     stage that makes several model calls can outlast it (a heartbeat or a per-stage lease).
  5. **It is tested through the worker, not only through the helper.** A stage-level test, with a provider that
     observes the database as `test_the_model_is_never_called_while_a_database_transaction_is_open` does, must show
     that no session is idle in a transaction during a model call made by a stage run by the worker, and that a
     failure part-way through leaves no stage output but keeps the invocation records.

## Consequences
- Every AI call from M5a onwards is attributable (prompt version, model, input hash, outcome, attempt) and its
  failures are visible in SQL without any document text.
- Fabricated structure cannot reach a caller: the only way to get a value is to pass strict validation.
- The interface has not met a real provider. Streaming, timeouts, usage metadata beyond token counts, tool calls, and
  provider-specific failure codes may need amendments when M5a adds the first adapter.
- Replay recordings keep each rendered input in full, so a change to a prompt's template or the retry wording
  finds no recording and fails loudly. The cost is that recordings must be re-authored when a prompt changes.
- The code reasons are pydantic's error types; a pydantic upgrade can rename one, which would make runs from before
  and after hard to compare. Recorded rows are not rewritten.
- The attempt cap, the output-size limit (100,000 characters), and the sanitising rule are constants, not settings.
- `payload_state` agreeing with the payload row is kept by the recorder and the purge, and tested; the database
  enforces only that a purged payload holds no text and that a payload is never deleted.
- **ADR-0013 and this ADR cannot both hold for a model-backed stage as ADR-0013's handler contract is written.** The
  conflict is dormant until M5a and is recorded in the last decision above, with what M5a must do about it. This
  ADR does not change ADR-0013's decisions; ADR-0013 carries a dated pointer here.
- The 10-minute run lease of ADR-0013 is untouched: M4 adds no stage, and M5a must still revisit it as part of that
  resolution.

## Alternatives considered
- **An AI framework or SDK-first design (for example LangChain, LiteLLM, or a vendor SDK).** Faster to a first
  answer, but its types leak into the domain and its retry and parsing behaviour is hidden, against ADR-0003 and
  AGENTS.md section 2. Adapters can still wrap an SDK inside `ai/client/` later.
- **Selecting a provider now.** Premature: no consumer exists, CI must not call a live model, and the choice
  deserves its own record with the extraction requirements in front of it.
- **Provider-native structured output as the validation.** Never trusted alone (AI-ARCHITECTURE section 6.1); our
  checks run regardless.
- **Tolerant parsing (strip fences, repair JSON, coerce types).** Raises recall and hides drift; rejected like fuzzy
  quote matching in ADR-0003.
- **Recording invocations in the caller's transaction.** Simpler, but a failed stage would erase the evidence of
  what the model said, which is the debugging record.
- **Linking invocations to `processing_run` now** by allowing a run without a document version and adding an
  `evaluate` stage. Invasive to a table with a guard trigger, composite keys, and a public API, for no behaviour M4
  needs.
- **Storing prompts only in code.** No immutable record of what a past call was asked, and no way to prove a
  prompt was not edited in place.
- **JSONB for output schema, parameters, and reason details.** Rejected under DATA-MODEL section 4.8; columns and a
  checked domain are enough.

## What would justify revisiting
The first real adapter showing that `generate_structured` cannot express what a provider needs, comparability
problems from pydantic's codes, or a decision to adopt an orchestration framework behind the interface. Relaxing the
rule that a model is never called inside a transaction is **not** something M5a may decide alone: it needs a new ADR
that supersedes the decision above.

## Amendments

### 2026-10-25: embeddings through a separate `EmbeddingProvider` (M12) — Accepted in part 2026-10-26 (items 1, 2, 5, and 7); items 3, 4, and 6 and the effects remain Proposed
**Status of this amendment:** **Accepted in part by the project owner on 2026-10-26: items 1, 2 (without P-07 and P-08), 5, and 7 of the *Decision*. Every other part is Proposed and is not accepted; see the *Acceptance record* after the table below.** It was written as Proposed on 2026-10-25 for M12, which has not started, and was wholly Proposed until 2026-10-26. It carries out the decision above that "there is no `embed` method until M12, which will add it by amendment". The original decisions above are not edited: `Provider`, its one
operation, and its five implementations (the fake, the replay, the Anthropic adapter, and the golden and oracle models of `extraction`) are unchanged. The companion [ADR-0025](0025-semantic-and-hybrid-retrieval.md) (also Proposed) holds the table, the retrieval, and the evaluation design. The planning record is [`docs/reviews/M12-decisions.md`](../reviews/M12-decisions.md),
whose labels (`SD-n`, `P-nn`, `A-n`, `T-n`, `N-1`, `C1` to `C5`, `DI`, `PP`, `SU`) this text uses. The route the owner chose (O-1) is that this amendment is accepted first and ADR-0025 in part; *Scope of the proposed acceptance* below records which sections would be accepted as design intent (`DI`), which parameters stay Proposed (`PP`), and which section is unresolved
(`SU`). The owner confirmed that table on 2026-10-25, and confirming it accepted nothing. The values and choices the owner adopted **for drafting** (SD-4, SD-11, SD-14, P-05, P-07, P-08) stay Proposed until an ADR text that carries them is accepted. Writing this amendment authorises nothing else, and accepting it would not either: no implementation, migration, database access,
probe or analysis (T1 to T8, N-1), evaluation, commit or push, and no change of infrastructure, dependencies, CI, or configuration. Tags: **[R]** an existing behaviour of the code or a requirement of a document, with its source; **[inference]** reasoning, not a tested fact; **UNRESOLVED** no value or rule is proposed.
*Note, 2026-11-02: ADR-0025 was accepted in part on that date (see its Acceptance record). Statements in this amendment that ADR-0025 is Proposed describe 2026-10-26. No decision of this amendment is changed by this note. Later the same day the owner accepted item 3 in part, items 4 and 6 as revised, the *Effects* row, and P-07: see the *Acceptance record (2026-11-02)*.*

**Decision (items 1, 2, 5, and 7 accepted in part on 2026-10-26; items 3, 4, and 6 proposed).**
1. **A separate protocol, and what the flag means.** A new `EmbeddingProvider` protocol in `ai/type/embedding.py`, beside `Provider` in `ai/type/provider.py`. `ProviderCapabilities.embeddings` keeps its meaning, whether a *generation* `Provider` can also embed, and stays `false` for all five implementations: embedding is not requested through `Provider`. The capability that the
   roadmap calls "Provider `embed` capability activated" is met by the sibling protocol and not by the flag (see *Effects on other documents*). The comment above the flag in `ai/type/provider.py` (line 105 on 2026-10-25), which says the flag is declared so that the interface does not change when embeddings arrive, becomes stale under this amendment and is edited at
   implementation (a comment only; the owner's decision O-9). Adapters live in `ai/client/` as the existing ones do, and no service or controller imports them, so the entry point and tests choose the embedder. *Acceptance: **accepted 2026-10-26**, as worded, with the meaning of the `embeddings` flag and the comment edit of O-9.*
2. **The contract.** Plain dataclasses; no SDK type crosses the boundary; expected problems are returned, not raised.
   ```python
   class EmbeddingProvider(Protocol):
       name: str            # short lowercase name, recorded on the run (P-05: fake-embedding)
       model: str           # the versioned identifier, checked by MODEL_ID_PATTERN (P-05: fake-char-pattern@1)
       test_only: bool      # True for the fake: whatever it produces is labelled test-only wherever it is shown (SD-8)
       def embed(self, request: EmbeddingRequest) -> Embeddings | ProviderFailure: ...

   EmbeddingRequest(texts)                                   # the texts to embed, in order; the model is not a field of the request
   Embeddings(vectors, model, dimension, input_tokens)       # one vector per text, in order; the model and dimension the provider reports
   ```
   **One instance serves one model.** A request has at most 64 texts (P-07); a reported dimension is within 1 and 4,096 (P-08); both stay Proposed. `ProviderFailure` is the existing type with its existing closed set of codes. Expected problems are returned, not raised. An adapter that raises is recorded by the worker as `internal_error`, without its message
   [existing behavior of `worker_service`; the documents list `internal_error` as an error code but do not state this mapping]. *Acceptance: **accepted 2026-10-26**, without P-07 and P-08, which stay Proposed. Of the shape, what is accepted is the fields shown in the code block above: `EmbeddingRequest(texts)` and `Embeddings(vectors, model, dimension, input_tokens)`, with `test_only` and one instance per model. The other fields of `EmbeddingRequest` and the type of `input_tokens` are not decided and are not accepted (see *Open items*). `fake-embedding` and `fake-char-pattern@1` in the comments are examples: P-05 is carried by ADR-0025 D2 and stays Proposed.*
3. **The reply is untrusted and checked (UNRESOLVED; the whole section is `SU`).** Raw reply data is never trusted (AGENTS.md section 8). The checks proposed, before any vector is used or stored: (a) the number of vectors equals the number of texts; (b) the reply's `model` is the instance's `model`, and the run's; (c) every vector has `dimension` elements, and `dimension` is within P-08; (d) every
   element is finite; (e) no vector is all zero; (f) the norm is acceptable, **where the rule is UNRESOLVED (P-14)** *(decided 2026-11-02, later: see the acceptance note below)*; (g) one model and one dimension for the whole run, across batches. Checks (a) to (e) and (g) are as stated; (f) and the bounds of P-08 are the unresolved part, and the section is not accepted until they are.
   - *N-1, the analysis that would settle (f), is approved in principle by the owner (2026-10-25) and has **not** been run.* It is a code-and-test analysis with no database; its script lives outside the repository (A-3) until a chosen rule becomes a repository test at implementation; it runs only on the owner's separate instruction. *Criteria:* **C1** the sum of squares does not overflow; **C2** it does not underflow to zero for a non-zero vector; **C3** the product of two norms does not overflow; **C4**
     the cosine is finite and within [-1, 1] up to rounding; **C5** the absolute error of the computed cosine, against the exact (fractional) cosine, is at most **10⁻⁹**, about 1/500 of the half step (5×10⁻⁷) of the 10⁻⁶ rounding of P-09. The owner replaced C5's first wording (a relative error far below the rounding step), because a relative error is unbounded for a cosine near zero. *Rule families compared:* (A) finite and positive only; (B) a
     norm inside a band; (C) normalize first using a minimum norm, then multiply. *Cases:* dimensions 1, 256, and 4,096; large, small, mixed, and subnormal elements; against an exact fractional computation, after reasoning about the limits of IEEE-754 doubles. *Output:* a table of vector class × rule family × pass or fail per criterion, with the recommended rule as a formula; the numbers and the margin are the owner's. If P-08 or P-09 changes, the criteria are
     revisited. *Note, 2026-11-02: N-1 was run once on that date (planning record 6.27, section 6.27 of `docs/reviews/M12-decisions.md`). Its results are observations of the specified cases; they select no rule and no value, and check (f) and P-14 stay UNRESOLVED.*
   - **No conclusion about numerical safety is drawn or implied by this text.** Rule family (A) is not shown to be safe: the product of two finite norms can overflow, and the rule does not catch a finite norm that gives a non-finite cosine **[inference]**; it could stand only if it fits the final contract of this section and of ADR-0025 D6. *Acceptance: **accepted in part by the project owner on 2026-11-02** (option A of the decision package). Accepted as worded: that raw reply data is never trusted and that the checks are made before any vector is used or stored; and checks (a), (b), (c) as to the vectors only (every vector has exactly `dimension` elements, and `dimension` is at least 1), (d) (read as: every element is a finite number), (e), and (g). **Not accepted, and still Proposed or UNRESOLVED:** the bounds of `dimension` in check (c) (P-08); check (f), the norm rule (P-14); the analysis N-1; and the paragraph above, which stands as written. The section's status changes from `SU` to `DI` for the accepted checks and stays `SU` for the bound of (c) and for (f). Accepting these checks authorises no implementation, database operation, probe, N-1 run, or commit.*
   - *Update, 2026-11-02 (later): the owner decided P-14 (option (i)), and with it check (f).* A vector is acceptable only if `math.hypot` of its elements is finite and lies in [1e-100, 1e100], checked when the vector is written and when it is read, and not restricted to the fake. N-1 (run once on 2026-11-02, planning record 6.27) is supporting evidence only. The bounds of P-08 in check (c) stay open, and this update does not accept ADR-0025 D4 as a section.
4. **Failure mapping follows what `extract` does,** with **no new run error code** (`extraction/service/extract_stage.py`, `error_to_stage_error`, as it stands on 2026-10-25) **[R]**:

   | How the call ended | Run error code | Retryable |
   |---|---|---|
   | `ProviderFailure` with code `no_recorded_response` | `no_recorded_response` | no |
   | `ProviderFailure` with code `unauthorized` or `rejected_request` | `provider_unavailable` | no |
   | any other `ProviderFailure` code (`unavailable`, `timeout`, `rate_limited`) | `provider_unavailable` | yes |
   | a reply that fails an accepted check of section 3 ((a), (b), (c), (d), (e), (g)) | `model_output_invalid` | yes, as for `extract` |
   | the run's component, provider, or model is not the code's | `component_unavailable` | no |
   | the document has no subject when the run commits | `source_unavailable` | no |
   | an adapter that raises | `internal_error`, recorded by the worker without its message | yes (the worker's) |

   `model_refused` is not used: an embedder has no refusal. A search request does not use run error codes. A failed call of the embedder is `503 embedder_unavailable` (ADR-0025, P-13b). A reply to the search phrase that fails a check which depends on the phrase (in M12, check (e), an all-zero vector) is `422 phrase_not_embeddable` (ADR-0025, P-13f; D2, D9 step 6). **A reply that fails any other accepted check is `503 embedder_unavailable`.** The worker bounds the attempts to three (`MAX_ATTEMPTS`), so a failure that is deterministic, as a check failing on the same text would be, fails three times and stops. *Acceptance: **accepted by the project owner on 2026-11-02, as revised** (proposal B in full). The revision: the fourth row names the accepted checks of section 3 and no longer depends on the whole section; two rows are added that restate accepted ADR-0025 D3 (a run whose component, provider, or model is not the code's fails `component_unavailable`; a document with no subject when the run commits fails `source_unavailable`, as `extract` does); the search paragraph is brought into line with accepted ADR-0025 D9 step 6 and CD-3b, and decides the one case that D9 left open (a reply that fails an accepted check other than (e) is `503 embedder_unavailable`: the embedder misbehaved, not the phrase). The status of a search reply that fails check (f) is not decided (P-14). *Update, 2026-11-02 (later): check (f) is decided (P-14). By this item's own rule for any other accepted check, a search reply that fails (f) is `503 embedder_unavailable`, and P-13f stays the all-zero vector (check (e)) alone. This is the assistant's reading of the owner's instruction that the phrase-dependent check stay consistent with the accepted contract, recorded for the owner to correct. Confirmed by the owner on 2026-11-02 (after the S4 questions): a search reply that fails an accepted check, the norm band included, is `503 embedder_unavailable`.* The earlier wording, which said that a search request's embedder failure is `503 embedder_unavailable` and tied the fourth row to the whole of section 3, was not accepted and is replaced.*
5. **No embedding call inside a transaction; the `embed` stage is two-phase.** The rule above is unchanged and applies to embedding calls as to any model call. The `embed` stage is a two-phase `Stage` (ADR-0013 amendment of 2026-10-13): `prepare` runs with no transaction open, reads its input in short transactions, calls the embedder in batches, calls the heartbeat **before each batch**, and validates every reply; `commit`
   runs inside the worker's transaction, writes the rows, and the worker marks the run `succeeded` in that same transaction. The runtime guard of that amendment, `assert_no_transaction_open`, is called before every `embed` call as `structured_output.generate` calls it before every model call (proposed; where the call sits is for implementation). A search request embeds its phrase before it opens any
   transaction (ADR-0025, D10). The stage's steps, identity, and rows are ADR-0025, D3. *Acceptance: **accepted 2026-10-26**, as worded, with a heartbeat before each batch. The references to ADR-0025 point to a text that is still Proposed and do not accept it.*
6. **Provenance is the embed run and the embedding row, not `ai_invocation`.** This is an exception to "each model call is an `ai_invocation`" above, which is not edited. That record requires a prompt version (`ai_invocation.prompt_version_id` is NOT NULL, migration 0008) and records a prompt's output; an embedding has neither. Migration 0011's foreign key `(processing_run_id, prompt_version_id)` and its trigger `ai_invocation_matches_run_provider` mean that an invocation cannot be linked to a run that has no prompt. The test 'an invocation cannot be linked to an embed run' (`backend/tests/db/test_embedding_schema.py`) was run on PostgreSQL 18.4 on 2026-11-02 and passes: with the provider and model of the run, the foreign key refuses the link; with another provider, the trigger refuses it first. What answers AGENTS.md section 8's questions for a vector is the `embed` run (stage, component and version, provider, model, parent chunk run, times, error code) and the `embedding` row (model, dimension, vector), with the chain chunk → segment →
   document version for the location. *Acceptance: **accepted by the project owner on 2026-11-02, as revised** (the named test has been run and the inference tag is removed). `input_tokens` of a reply has no column and is not stored.*
7. **Only the deterministic fake, and no replay embedder.** M12 builds one embedder: the deterministic fake of ADR-0025, D2 (SD-4, SD-11). No hosted model, external API, credential, or network call (SD-14), and no replay embedder. Normal CI uses only the fake (AGENTS.md section 8). Any real embedding provider needs its own ADR and the owner's approval. *Acceptance: **accepted 2026-10-26**, as worded. The reference to ADR-0025 D2 points to a text that is still Proposed and does not accept it.*

**Effects on other documents (at implementation, not now; nothing here edits them).** `docs/AI-ARCHITECTURE.md` section 4 (it says there is no `embed` method until M12) and section 13 (its provenance table answers "which model and provider" through `ai_invocation`; for a vector the answer is the run and the row); `backend/tests/db/test_provenance_conformance.py` (the map of the section 13 questions, and the named test of section 6);
the roadmap's change log, with one row recording that the roadmap says "Provider `embed` capability activated" and that a sibling protocol meets the capability but not the wording; and the comment of `ai/type/provider.py` (section 1). *Acceptance: **accepted by the project owner on 2026-11-02, with timing:** `docs/AI-ARCHITECTURE.md` sections 4 and 13 and `backend/tests/db/test_provenance_conformance.py` are changed together, in the slice that creates the `embed` stage; the roadmap's change-log row is made in the M12 report; the comment of `ai/type/provider.py` was changed in S1 (O-9).*

**Scope of the proposed acceptance** (the owner confirmed this table on 2026-10-25; confirming it accepted nothing). `DI`: the design intent of the section, as worded, would be accepted. `PP`: the parameters listed stay Proposed. `SU`: the whole section is unresolved and would not be accepted. The last column lists choices without a P-ID that would be accepted with the row.

| Section | Status | Stays Proposed | Choices without a P-ID accepted with the row |
|---|---|---|---|
| 1 | DI | none | the meaning of the `embeddings` flag; the comment edit (O-9) |
| 2 | DI + PP | **P-07, P-08** | the shape of `EmbeddingRequest` and `Embeddings`; `test_only`; one instance per model |
| 3 | **SU** | the whole section (it contains P-08 and P-14) | none |
| 4 | DI | none | the mapping of failures follows what `extract` does |
| 5 | DI | none | a heartbeat before each batch |
| 6 | DI | the named test has not been run; the sentence carries an inference tag | provenance through the run and the rows, not `ai_invocation` |
| 7 | DI | none | none |
| Effects on other documents | DI | none | the list of documents and the test changed at implementation |

**Acceptance record (2026-10-26).** *Accepted by the project owner, in part* (the option called S2 in the planning record): items 1, 2, 5, and 7 of the *Decision*, as worded, together with the choices that the last column of the table above lists for those rows (the meaning of the `embeddings` flag and the comment edit of O-9; the shape of `EmbeddingRequest` and `Embeddings`, `test_only`, and one instance per model; a heartbeat before each batch). SD-4 (item 1) and SD-11 and SD-14 (item 7) are accepted as worded in those items; the same settled decisions in ADR-0025's table stay Proposed there until ADR-0025 is accepted. *Not accepted, and still Proposed:* item 3 (`SU`: it contains P-08 and P-14, and N-1 has not been run), item 4, item 6, *Effects on other documents*, and the values P-05, P-07, and P-08. *How the owner treated the wording that links the sections* (answers C1 to C4 of 2026-10-26): (C1) item 4's row for 'a reply that fails a check of section 3' is excluded from any later acceptance of item 4, because section 3 is `SU`; (C2) the statement in item 4 that a search request's embedder failure is `503 embedder_unavailable` is to be revised once the owner's decision CD-3b is taken into account, or excluded, before item 4 is proposed again: the owner decided on 2026-10-26 (ADR-0025, P-13f; planning record 6.18) that a search phrase whose vector fails check (e) is refused `422 phrase_not_embeddable`; (C3) the 'shape' accepted in item 2 is the fields shown in its code block only; (C4) item 6 keeps its inference tag and the disclosure that its named test has not been run. References in the accepted items to ADR-0025 point to a text that is still Proposed and do not accept it. Accepting these items authorises no implementation, migration, database access, probe or analysis (T1 to T8, N-1), evaluation, commit or push, and no change of infrastructure, dependencies, CI, or configuration. **This does not complete G-ADR,** which ADR-0025 defines as accepting that ADR and this amendment, in part. *Record-keeping follows ADR-0020:* the status line at the top of this ADR, the heading and the status paragraph of this amendment, the marker at each item, this record, and the row and closing paragraph of the ADR index. The roadmap's change-log row is deferred to the M12 report. The original decisions of this ADR are not edited.

**Acceptance record (2026-11-02).** *Accepted by the project owner, on the decision package of that day:* item 3 in part (the six checks of its marker), item 4 as revised, item 6 as revised, the *Effects on other documents* row with the timing in its marker, and the value **P-07** (a request to an embedder has at most 64 texts: a ceiling, not a measured value; item 2's sentence "A request has at most 64 texts (P-07)" is accepted with it). *Still Proposed or UNRESOLVED:* the values P-05 and P-08; the bound of `dimension` in check (c); check (f), P-14, and N-1; the remaining *Open items*. *How the earlier exclusions stand:* (C1) lifted for the six accepted checks, because the fourth row of item 4 now names them; (C2) met by the revision of item 4; (C3) unchanged; (C4) met by the revision of item 6. ADR-0025 was accepted in part on 2026-11-02, with an addendum of the same day that accepts P-13a, P-21a, P-21b (with A-7 = B1), and P-20 A, so the references to ADR-0025 in this amendment now point to a text that is accepted in part, not Proposed. No database authorisation, probe, evaluation, commit, push, or change of infrastructure, dependencies, CI, or configuration is part of this acceptance. *Record-keeping follows ADR-0020:* the status line at the top, the marker at each item, this record, and the row and a dated paragraph of the ADR index. The original decisions of this ADR are not edited.

**Acceptance record (2026-11-02, later).** *Decided by the project owner, after N-1 Gate 3 (planning record 6.28):* **P-14**, option (i), with LOW = 1e-100 and HIGH = 1e100, which defines check (f) of item 3: `math.hypot` of the elements of a vector is finite and lies in [LOW, HIGH]; checked when the vector is written and when it is read; not restricted to the fake. N-1 is supporting evidence, not an acceptance. In a search, a reply that fails (f) is `503 embedder_unavailable` under item 4 as revised (the assistant's reading, confirmed by the owner on 2026-11-02 after the S4 questions). *Still Proposed or UNRESOLVED:* the values P-05 and P-08 and the bound of `dimension` in check (c); the remaining *Open items*. ADR-0025 D4 as a section is not accepted by this. No database authorisation, probe, evaluation, commit, push, or change of infrastructure, dependencies, CI, or configuration is part of it. The code that checks (f) is `ai/service/embedding_check.py` (`norm_in_band`, `NORM_LOW`, `NORM_HIGH`).

**Open items.** P-07 and P-08 (adopted for drafting, Proposed); P-14 and N-1 (section 3: UNRESOLVED; N-1 not run, and gated on the owner's separate instruction; *superseded: N-1 was run once and P-14 decided on 2026-11-02, see the later acceptance record*); the named test of section 6 (not run). *Gaps found while drafting, not decided by the adopted decisions:* the fields of `EmbeddingRequest` beyond the texts; the type of `input_tokens`, which a reply carries and which has no column to be recorded in (`processing_run`
has none, and no `ai_invocation` is written), so it is returned and not stored unless a later decision adds one **[inference]**; where the fake lives in `ai/client/`; and the retryability of a reply that fails a check, which this text takes from `extract`.

**Consequences.** The `ai` module has two provider protocols, and a service that needs embeddings asks for the sibling protocol and not for a capability flag. `ProviderCapabilities.embeddings` is `false` everywhere, and says so for the generation protocol only. An embedding leaves no `ai_invocation` row, so none of that table's payload, retention, or purge machinery applies to a vector, and the latency and token counts of an embedding call are
not in that table. The `embed` stage's heartbeat before each batch keeps the 10-minute lease meaning silence, as for `extract`. A failed or abandoned `embed` run leaves no `embedding` row.

**Alternatives considered.** *Activating `embeddings` on `Provider`* with an `embed` method: not chosen (SD-4), because it would change a protocol that five implementations satisfy and make the flag the contract. *A replay embedder:* not chosen (SD-11). *A real or hosted embedding provider:* not chosen (SD-14); it would need its own ADR. *Recording an embedding as an `ai_invocation`:* not chosen; the record requires a prompt version an embedding does not have (section 6).

**What would justify revisiting this amendment.** A real embedding provider, a provider whose requests or replies the contract cannot express (a different batch limit, a normalised or sparse vector, a reply without a dimension), or the outcome of N-1.
