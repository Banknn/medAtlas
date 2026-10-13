# ADR-0014: The AI provider interface, prompt registry, invocation recording, and evaluation harness

**Status:** Accepted (2026-10-13, confirmed by the project owner). Written as Proposed in M4. The project owner accepted
it on the condition that it record the conflict with ADR-0013's worker-handler contract and the design constraint
that places on M5a; both are recorded below (the last decision, and the matching consequence), and the decisions
themselves were not changed.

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
