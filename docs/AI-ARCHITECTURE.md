# MedAtlas: AI Architecture

How AI is used in MedAtlas, how it is constrained, and how it is measured. Product intent:
[`PROJECT.md`](PROJECT.md). System design: [`ARCHITECTURE.md`](ARCHITECTURE.md). Entities referenced here
(`processing_run`, `ai_invocation`, `fact`, `source_span`, ...): [`DATA-MODEL.md`](DATA-MODEL.md).
Rules: [`/AGENTS.md`](../AGENTS.md) §8.

**Status:** a design that is implemented one milestone at a time. **M4 built the AI foundation**: the provider
interface, the fake and replay providers, the prompt registry, the structured-output helper with bounded retry,
invocation recording, payload purge, closed-world id checking, and a minimal evaluation harness (sections 3, 4, 6.1,
10, 13, and 13.1 carry **Implemented (M4)** notes; [ADR-0014](adr/0014-ai-provider-interface-and-invocation-recording.md),
[`EVALUATION.md`](EVALUATION.md)). Nothing medical is built on it yet: no extraction, normalization, retrieval,
answering, or agent. **M5a (condition extraction) is the first medical use**: sections 5, 6, 10, and 13 carry **Implemented
(M5a)** notes, with [`EXTRACTION.md`](EXTRACTION.md), [ADR-0015](adr/0015-fact-storage-and-extraction-idempotency.md), and
[ADR-0016](adr/0016-model-provider-and-secrets.md). The one real provider is the Anthropic Messages API through a thin
standard-library adapter; no framework or SDK is used, and the default provider is the offline replay. **M5b extends
extraction to observations, medication statements, and their time** ([ADR-0017](adr/0017-temporal-context-document-date-and-new-fact-types.md),
accepted 2026-10-15; sections 5, 6, and 10 carry **Implemented (M5b)** notes): one combined prompt, per-kind validation, a deterministic
temporal resolver, and a larger golden evaluation. **M8 extends extraction to procedures and events** ([ADR-0021](adr/0021-procedure-event-and-the-timeline.md), accepted 2026-10-22; sections 5 and 6 carry **Implemented (M8)** notes): the same prompt name at version 2 reads five kinds, with the same validation layers and the same resolver. **M7 adds normalization** ([ADR-0020](adr/0020-terminology-and-normalization.md), accepted for D1 to D4 and only what they need, the rest `Proposed` (the checks of a model's reply other than discarding a pair not in the list shown are built and kept, not accepted),
[`TERMINOLOGY.md`](TERMINOLOGY.md); sections 7, 10, and 11 carry **Implemented (M7)** notes): rules match a wording to a loaded concept first, a model is asked only
about what is left and may only choose from the list it is shown, and every code it names is checked against that list.

---

## 1. Principles

1. **AI is untrusted input.** Model output is parsed, schema-validated, and domain-validated before it
   can become data (AGENTS.md §8).
2. **AI proposes; deterministic code disposes.** Models never write trusted data, never decide state
   transitions, never choose what is shown as verified.
3. **Evidence is checkable.** Anything AI says about a document must carry a quote that deterministic
   code can find in that document.
4. **Replaceable by design.** One narrow provider interface; no domain code imports a provider SDK.
5. **Measured, not eyeballed.** Every AI capability ships with an evaluation (§10).
6. **Uncertainty is preserved.** The system prefers "insufficient evidence" over a fluent guess.
7. **Research tool.** AI never diagnoses, recommends treatment, or gives dosing (see §11).

---

## 2. Deterministic Logic vs AI Behavior

This boundary is the core safety property of the architecture.

| Concern | Deterministic application code | AI model |
|---|---|---|
| Document storage, hashing, versioning | ✔ | |
| Parsing text into segments and locations | ✔ (OCR, if used later, is a tool whose output is still treated as untrusted text) | |
| Choosing which segments go into a prompt | ✔ | |
| Rendering prompts from versioned templates | ✔ | |
| **Proposing** facts, quotes, and candidate mappings from text | | ✔ |
| Parsing and schema-validating model output | ✔ | |
| Locating quotes in the source and computing offsets | ✔ | |
| Domain validation (types, units, dates, polarity values, allowed enums) | ✔ | |
| Resolving relative dates to ranges | ✔ | |
| Looking up and validating terminology codes | ✔ | |
| Assigning origin, verification state, certainty category | ✔ | |
| Accepting/rejecting proposals; persisting data | ✔ | |
| Human verification decisions | Human | |
| Retrieval ranking (keyword; vector similarity is numeric but model-derived) | ✔ (embedding vectors come from a model) | embeddings only |
| **Drafting** an answer or summary from retrieved evidence | | ✔ |
| Checking that each cited item exists and the quote is in the source | ✔ | |
| Deciding whether an answer is stored as supported, partial, unsupported, insufficient | ✔ | |
| Producing inferred facts | ✔ (derivation rules; validation; closed-world fact ids; state assignment) | Proposal only (AI-assisted inference) |
| Refusing clinical advice requests | ✔ (policy check) plus model instructions as defense in depth | |
| Executing agent tools and enforcing limits | ✔ | Plans which allow-listed tool to request |
| Scoring evaluation runs | ✔ | A model may be used as a *secondary*, clearly flagged judge; never the only measure |

Rule of thumb: if an outcome affects stored data or what a user is told is supported, a deterministic
check stands between the model and that outcome.

---

## 3. Components

```text
                      ┌───────────────┐
 services ───────────▶│  ai module     │
 (extraction,         │  ├ provider interface (port)            ─▶ provider adapters (client/)
  research,           │  ├ prompt registry (versioned templates + output schemas)
  terminology)        │  ├ invocation recorder (ai_invocation)
                      │  └ structured-output helper (parse + schema validate + retry policy)
                      └───────────────┘
 extraction ── builds prompts, supplies schema, performs domain validation, creates fact proposals
 research   ── retrieval + grounded generation + citation verification
 search     ── chunks, keyword index, embeddings, ranking
 terminology── concept lookup, normalization rules
 evaluation ── datasets, runners, metrics
```

- The **`ai` module is generic**: it knows prompts, schemas, calls, and records. It knows nothing about
  medicine, facts, or subjects. Prompt templates and output schemas are **authored in the domain module
  that uses them** (`extraction`, `research`, ...) and registered with `ai`, which versions them
  immutably and records their use.
- **Domain modules own domain validation.** `extraction` decides what a valid condition fact looks like.
- Orchestration is **explicit service code** (step 1, step 2, ...), not an opaque agent framework.
  A third-party AI framework may be adopted only by ADR and only behind these interfaces.

**Implemented (M4).** The `ai` module (`type/ client/ repo/ service/`, no controller) imports only `platform`, which a
test enforces. The one consumer is the `evaluation` module's smoke task, which writes a prompt and an output model
with no medical content and registers them. `closed_world.find_unknown_ids` is the single check that a model cited
only ids it was given (exact string comparison; a near match is a fabricated id). No service or controller imports
`ai/client`, so the entry point and tests choose the adapter, and a test fails if an AI SDK is imported outside it.

---

## 4. Model/Provider Abstraction

A small interface defined by the `ai` module; adapters live in `ai/client/`.

Conceptual capabilities (not a final signature):

- **`generate_structured(prompt, output_schema, parameters)`** → typed result or a typed failure
  (unparseable, refused, provider error). Includes provider-reported model id and usage.
- **`embed(request)`**, on the sibling protocol `EmbeddingProvider` and not on `Provider` (M12, [ADR-0014](adr/0014-ai-provider-interface-and-invocation-recording.md) amendment) → vectors plus model id and dimension, or a typed failure.
- Optional later: **`generate_text`** (for drafting answers), **`generate_with_tools`** (agent steps).

Rules:

- Inputs and outputs are plain, provider-neutral types. No SDK types leak past the adapter.
- Provider specifics (JSON mode, tool-call formats, rate limits, retries/backoff) are handled inside the
  adapter. Policy-level retry (re-ask once after a validation failure) lives in the structured-output
  helper, with a hard attempt limit.
- **Capabilities are declared.** An adapter states what it supports (structured output, tools,
  embeddings, max context). Services request a capability, not a vendor.
- **Always-available non-network adapters:**
  - **Fake provider:** returns scripted outputs keyed by prompt + input hash; used in unit/integration tests.
  - **Replay provider:** replays recorded (synthetic) interactions; used for regression and evaluation in CI.
- **A model is never called while a database transaction is open** (ADR-0014). Each call is recorded in a
  transaction of its own, after it returns. A pipeline stage that calls a model must therefore be designed so that
  no transaction is open during the call (see ADR-0014, "Design constraint for M5a"). **Implemented (M5a):** a two-phase
  stage (`prepare` with no transaction, `commit` with the run's success), a heartbeat, and a runtime guard that makes
  `generate` refuse a call while a transaction is open (ADR-0013 amendment, accepted 2026-10-14).
- Switching provider or model changes configuration plus (possibly) prompt versions, and is detected by
  evaluation (§10), not by hope.
- **Where data goes.** Because prompts contain document text, each adapter is classified by whether
  data leaves the machine. Only synthetic data is permitted in this repository, but the
  classification is recorded now so the design does not assume it forever.

**Implemented (M4): the provider interface** (`ai/type/provider.py`). This is the whole of it:

```python
class Provider(Protocol):
    name: str                                   # short lowercase name, recorded on every invocation
    capabilities: ProviderCapabilities          # structured_output: bool, embeddings: bool
    def generate_structured(self, request: GenerationRequest) -> ProviderResult: ...

GenerationRequest(prompt: str, output_schema: Mapping, parameters: GenerationParameters)   # + .input_hash
GenerationParameters(temperature: float | None, max_output_tokens: int | None)
ProviderResult = Completion(text, model, input_tokens?, output_tokens?)   # the model answered (untrusted text)
               | Refusal(model, text?)                                    # the model declined
               | ProviderFailure(code)                                    # no answer; code in a closed set
```

- Expected problems are returned, not raised. An adapter that raises anyway is recorded as a `provider_error`
  (`adapter_error`) without its message. `ProviderFailure.code` is `unavailable` or `no_recorded_response` for now;
  real adapters add codes when they exist.
- `embeddings` is declared (all providers say `false`): embedding is not requested through `Provider`. `EmbeddingProvider` (`ai/type/embedding.py`) is a sibling protocol with its own `embed(request)`, and one instance serves one model. The only embedder is the deterministic, test-only **fake** (`ai/client/fake_embedder.py`, model `fake-char-pattern@1`): it compares patterns of characters and understands no word, language, or medicine. There is no replay embedder and no hosted one (M12). The checks every reply must pass before a vector is used or stored are in `ai/service/embedding_check.py` (one vector per text; the model asked for; one dimension of at least 1 that every vector has, and that stays the same across a run; finite numbers; no all-zero vector; a norm, by `math.hypot`, that is finite and in [1e-100, 1e100], which is P-14, decided by the owner on 2026-11-02; the ranking step of the semantic scan, `search/service/semantic_rank.py`, checks it again for every stored vector it reads, but the scan that feeds it is not built yet). The bounds of the dimension (P-08) are not decided, so they are not checked.
  `generate_text` and `generate_with_tools` are not declared either.
- **Fake** (`ai/client/fake_provider.py`): scripted answers keyed by the SHA-256 of the rendered input, handed out in
  order, so a test can fail once and then succeed; an unscripted input gets `no_recorded_response`.
  **Replay** (`ai/client/replay_provider.py`): answers from a checked-in file of recorded synthetic interactions,
  keyed the same way, always the same answer for the same input (format: [`EVALUATION.md`](EVALUATION.md)).
- `tests/unit/test_provider_contract.py` runs one contract against both; a future adapter joins it by adding a
  factory. Live providers are never part of normal CI.
- No SDK is a dependency and no provider is chosen (ADR-0014).

---

## 5. Extraction Pipelines

### 5.1 Flow

```text
document_version (parsed segments)
  │ 1. select input        deterministic: segments by section/size, with segment ids
  │ 2. render prompt       deterministic: prompt_version template + segments (delimited as data)
  │ 3. call model          ai module → ai_invocation (raw output goes to the payload table, §13.1)
  │ 4. parse               text → structure; failure ⇒ outcome `unparseable`
  │ 5. schema-validate     structure vs output schema; failure ⇒ `schema_invalid`
  │ 6. locate evidence     find each proposed quote in its segment; compute offsets
  │ 7. domain-validate     enums, units, dates, assertion attributes, subject, duplicates
  │ 8. persist             fact (origin=ai_extracted, verification=unverified) + typed detail
  │                        + evidence_link(s) + source_span(s)
  └ 9. record              validation summary on processing_run
```

### 5.2 Rules

- **Unit of work:** a processing run covers one document version; the model is called per segment
  group sized to the model's context. Each call is its own `ai_invocation`.
- **Per-proposal validation.** One bad proposal does not discard valid ones in the same response; it is
  recorded as rejected with a reason. A response that fails to parse or validate as a whole is recorded
  and (policy permitting) retried once with the error fed back.
- **Nothing partial becomes a fact.** Steps 6–8 for a proposal succeed together in one transaction or
  the proposal is not stored as a fact.
- **Rejected proposals are recorded**, because they are evaluation signal, not garbage: the invocation's
  validation details keep the layer, reason code, and proposal index; the proposal's text stays only in
  the raw output payload (§13.1), never copied elsewhere.
- **Deterministic extractors first.** Where structure already exists (e.g., a well-formed lab table), a
  rule-based extractor may produce facts with `origin = rule_extracted`; AI is used where rules cannot
  work. The same validation, evidence, and verification path applies.
- **Subjects.** The model is never asked to decide or suggest which subject a document belongs to; facts
  attach to the subject already assigned to the document. Extraction is refused for an unassigned
  document (DATA-MODEL 3.2a).

**Implemented (M5b).** One prompt (`extract_facts` v1, the successor of `extract_conditions` v1) reads three kinds of statement
in one reply, because one run uses one prompt version (DATA-MODEL 3.15). The model supplies words, never a date or an offset:
for a time it quotes the words that state it (which may be in another segment than the fact) and names the date words inside
them, and **deterministic code resolves them** (`temporal_resolver`: closed grammar, no clock, no default, a relative time only
against the recorded document date, and anything else `unresolved` with the words kept). Values, units, doses, ranges, flags,
and status words are the document's own words, each checked to be in its own quote; nothing is converted, calculated, or
inferred, and a status without the words that state it is rejected. A time that is not in the note rejects the whole
proposal. Re-extraction stays idempotent and a corroborating run never changes a stored time.

**Implemented (M8).** The prompt is `extract_facts` **v2** (a new immutable version of the same name; v1 stays stored) and the component
version is "2". It reads five kinds in one reply (conditions, observations, medication statements, **procedures, and events**); the text of
the three older sections is v1's word for word (tests pin it), and a planned procedure is told to be what the note says, never an order or
a schedule. A procedure and an event are the note's own words (checked to be in their own quote), carry the four assertion attributes, and
are read for a time exactly as an observation is, so **nothing new is trusted**: the same evidence layer, the same domain layer, the same
deterministic resolver, the same per-proposal rejection with codes only. A procedure or an event that the model obeys from an injected
order, by quoting the order's own words, is a known limit, counted by the golden evaluation (`forbidden_procedures`) and caught by human
verification, as for conditions and medicines. Re-keying every recording was the cost of the new version (EVALUATION.md).

---

### 5.3 Inferred facts

Inference is a **separate stage (`infer`)**, never a side effect of extraction. It is not scheduled in any
milestone yet; the rules are fixed now (DATA-MODEL 3.6, ADR-0002 amendment).

- **Producers:** a named, versioned deterministic rule, or an AI-assisted step. Both produce facts with
  origin `inferred`, a `derivation_kind` (`rule` or `ai`), and a `derivation_method`.
- **Evidence is facts, not text.** Support is expressed as evidence links to existing, non-rejected
  facts. For the AI kind, the model may cite only fact ids supplied in its prompt; any other id rejects
  the proposal (closed world, ADR-0003).
- **Validated like any AI output:** parse, schema, closed-world ids, domain checks; the result is
  `unverified` and needs a human decision. A model's inference confidence never verifies anything.
- **Extraction cannot "fall back" to inference.** A proposal without a verbatim supporting quote is
  rejected, not stored as inferred.
- **Never promoted.** An inferred fact keeps its origin forever. Research answers are interpretations, not
  inferred facts.
- **Prefer read-time computation.** Cheap, pure derivations (ages, durations, ordering) are computed when
  read and not stored.

---

## 6. Structured Output, Validation, and Evidence Grounding

### 6.1 Structured output

- Every AI task has a **versioned output schema** (alongside its prompt version). Output is requested in
  that structure; provider-native structured modes may be used inside adapters but are never trusted
  alone.
- Schemas describe **proposals**, not stored entities. They contain what the model should supply (type,
  value text, polarity, quote, temporal phrase, hedging, optional confidence), not ids, states, or
  provenance. Application code adds those.

**Implemented (M4).** The schema of a prompt is a pydantic model that must set `extra="forbid"`; its JSON Schema is
stored with the prompt version and sent with the request. Validation is `model_validate_json(text, strict=True)`:
no coercion ("3" is not an integer), no unknown field, no rescue of code fences or broken JSON.

### 6.2 Validation layers

| Layer | Question | Failure outcome |
|---|---|---|
| Parse | Is it syntactically the expected format? | `unparseable` |
| Schema | Does it match the output schema (types, required fields, enums)? | `schema_invalid` |
| Evidence | Does each quote occur in the provided source text? | proposal rejected: `quote_not_found` |
| Domain | Does it satisfy medical-data rules (valid unit for the observation, coherent dates, allowed assertion values, no cross-subject evidence)? | `domain_invalid` (per proposal) |
| Policy | Does it respect safety rules (no treatment recommendations presented as facts, etc.)? | rejected, flagged |

**Implemented (M4): parse, schema, and the size and refusal checks around them**, in
`ai/service/structured_output.py`. Outcomes: `ok`, `unparseable`, `schema_invalid`, `refused`, `output_too_large`
(more than 100,000 characters; the text is not kept), `provider_error`. A reply that is unparseable or schema-invalid
is asked for again once (two calls by default, three at most) with the *codes* of the problem appended, never the
model's words; the other outcomes are not retried. The reasons recorded are pydantic error *types* only (never
locations, which can be keys the model invented). **Implemented (M5a):** `domain_invalid` is an outcome for a reply
whose proposals the owning module rejected, each recorded by position, layer (`evidence` or `domain`), and reason code in
`ai_invocation_rejection`, never by its words; the calling module judges each proposal on its own (a closed-world check of
the segment label, a quote that must occur exactly once, a condition that must appear in its own quote), so one bad
proposal does not discard the good ones. A `domain_invalid` call is not retried.

**Implemented (M5b).** The domain layer now checks, per proposal and in codes: each text the proposal states is in its own
quote (a value, unit, flag, dose, and status words as whole tokens, so `1` is not found in `118` and `g/L` not in `mg/L`),
a status comes with its words, and a time's quote and date words are in the note (`time_unknown_segment`,
`time_quote_not_found`, `time_quote_ambiguous`, `time_expression_not_in_quote`). The reason codes are listed in
[`EXTRACTION.md`](EXTRACTION.md) section 1.

### 6.3 Evidence grounding

- **The model supplies a quote; the application finds it.** Models are unreliable at character
  offsets, so the model returns the exact quoted text (and the segment id it came from, which the
  application provided). Deterministic code locates the quote within that segment, computes offsets,
  and creates the `source_span`. If the quote does not appear verbatim (after a documented, narrow
  normalization such as whitespace collapsing), the proposal is rejected. Fuzzy matching is not used
  to rescue fabricated quotes.
- **Ids are closed-world.** The model may only cite segment/evidence ids that were included in its
  prompt. Any other id is a fabricated citation and is rejected.
- **Extracted values must be supported by the quote.** Where cheap and reliable, deterministic checks
  verify that the value (number, unit, term) appears in the quote. Otherwise the check is part of
  evaluation and human review.
- **Confidence is informational.** A model's self-reported confidence is stored but is not calibrated and
  never used alone to auto-verify anything. Verified status requires a human.

---

## 7. Normalization

- Prefer **deterministic normalization**: dictionaries, units conversion tables, rules, exact and
  normalized string matching against loaded terminologies.
- AI may **suggest candidate concepts** when rules find none. The system validates every suggested code
  against the loaded `concept` table; unknown codes are discarded (never stored or shown).
- Mappings are stored with method (`exact`, `rule`, `ai_suggested`, `human`) and start as `unverified`
  (the same verification vocabulary as facts).
- The original wording is retained on the fact; normalization adds, never replaces.
- Unit and value normalization is deterministic code with tests, never model arithmetic.

**Implemented (M7)** ([ADR-0020](adr/0020-terminology-and-normalization.md), [`TERMINOLOGY.md`](TERMINOLOGY.md)).
- *Rules first.* A wording is compared (Unicode compatibility form, case-folded, whitespace collapsed; for a unit, all whitespace
  removed) with the display text, code, and listed synonyms of the concepts of its kind in the latest loaded version of each system.
  One concept is a match (`exact` for display text or code, `rule` for a synonym); more than one is **ambiguous and maps nothing**.
- *The model chooses from a list.* Only for conditions, measurement names, and medicines, and only for what the rules did not match. The
  prompt (`suggest_concepts` v1, authored in `extraction`) shows **every concept of the kind** (at most 300, else the run fails) and up to
  40 wordings, as data, and asks for a system and a code or `null`. It is the closed-world rule of section 6.3 applied to codes: the
  model cannot cite a concept it was not given, and one that it names anyway (`concept_not_found`), a system without a code
  (`incomplete_concept`), a label it was not shown (`unknown_item`), or a label answered twice (`duplicate_item`) is **discarded and
  counted**, never stored. An accepted choice is a mapping with method `ai_suggested`, `unverified`.
- *Units are never put to a model.* The rules cover a unit; a converted number is a pure function computed when read, exact decimal
  arithmetic within one dimension, never stored (section 2, "Do not store what can be computed").
- *A valid code can still be wrong.* Validation proves the concept exists and is the right kind, not that it fits the wording. That
  is what the `unverified` state and the reviewer are for, and what the invalid-code rate and the "wrong" count of the golden
  evaluation (section 10) measure.
- *Privacy.* The prompt carries the wording of facts and the list of concepts, never the note.

---

## 8. Embeddings, Retrieval, and Evidence-Grounded Answering

### 8.1 Chunking and embeddings

- Chunks are produced deterministically from segments and keep a mapping to segment offsets, so every
  retrieved chunk resolves to `source_span`s.
  **Built in M11** ([ADR-0024](adr/0024-keyword-search-and-text-chunks.md), accepted 2026-10-24): a chunk is a piece of one segment's text (at most 2,000 characters, cut at a line break, a sentence end, or a space), with its
  offsets in characters, made by the deterministic `chunk` stage (no model) and enforced by the database to be exactly the segment's text at those offsets.
- Embeddings come from an `EmbeddingProvider`'s `embed`. The model id and version are stored per vector;
  changing models creates a new embedding set and triggers re-evaluation. Embeddings are derived,
  rebuildable data and are as sensitive as the text they encode.
- Vector storage and index technology is an ADR (default proposal: PostgreSQL with a vector extension,
  to keep one inspectable store).
- **Built so far in M12** ([ADR-0025](adr/0025-semantic-and-hybrid-retrieval.md), accepted in part 2026-11-02): the embedding contract and the fake embedder, the `embedding` table (a plain `double precision[]`; no vector extension and no index), and the manual `embed` stage with `POST /api/v1/documents/{document_id}/versions/{version_id}/embed`. **Not built yet:** retrieval over embeddings (semantic and hybrid), and everything in this section that depends on it. M11 built the chunks and the keyword branch.

### 8.2 Retrieval

```text
question ─▶ query analysis (deterministic; optional model-assisted rewrite, recorded)
         ─▶ keyword retrieval (full-text)  ┐
         ─▶ vector retrieval (embeddings)  ├▶ merge/rerank (deterministic fusion; optional model reranker, recorded)
         ─▶ filters (subject, document, date, fact state)  ┘
         ─▶ evidence set: chunks and facts, each with location
```

Retrieval returns **evidence with locations**, plus its scores and the method that found each item, so
results are explainable ("matched because: keyword X; semantic similarity 0.8").

Facts used as evidence follow the default-view rule (DATA-MODEL §4.4): `rejected` facts are excluded,
and `unverified`, `hedged`, and `inferred` facts are passed to the model with their state so the answer
can say so.

**Built in M11 (keyword retrieval only; no model is involved).** `GET /subjects/{id}/search` is the full-text branch above for one subject, with the filters (document type, fact state, date). It returns two lists
that are never merged: **passages** (chunks, each with its segment, offsets, and version) and **facts** (matched on the current revision's typed words only, each with its state, certainty, and polarity), each hit with its
`method` (`keyword`), its `score` (`ts_rank_cd`), the words that matched, and highlight ranges of the text. There is no query analysis, no rewrite, no fusion, and no reranker. The retrieval baseline (EVALUATION.md,
*Retrieval baseline*) is measured on queries made from the M10 answer keys; M12's semantic and hybrid retrieval are to be compared on the same queries. The keyword branch searches the words of a fact, not its evidence quote:
the quote is a passage and is found as one.

### 8.3 Grounded answering

```text
1. retrieve evidence set (ids fixed)
2. prompt: question + numbered evidence items; instruction to answer only from them, cite item ids,
   and say when evidence is insufficient
3. model returns structured claims: [{text, cited_evidence_ids[], quote?}], plus status
4. deterministic checks per claim:
   - every cited id ∈ evidence set                          (else: unsupported)
   - quoted text (if given) occurs in the cited item        (else: unsupported)
   - claim has ≥ 1 citation                                 (else: unsupported)
5. store as ai_interpretation with per-claim grounding status:
   supported | partially_supported | unsupported ; overall: answered | insufficient_evidence | declined
6. UI shows only labeled AI interpretation; unsupported claims are visibly flagged or withheld
```

Rules:

- **Whether a claim is *entailed* by its cited text** cannot be fully checked deterministically. Step 4
  guarantees the citation *exists and is real*; it does not guarantee the citation *supports the claim*.
  Entailment is assessed through evaluation (§10) and human review, and the UI never implies more than
  step 4 establishes.
- If the evidence set is empty or weak, the system returns `insufficient_evidence` and records an
  `information_gap`. It must not answer from the model's general knowledge for subject-specific
  questions.
- Answers distinguish what the sources **state** from what is **inferred**, and show uncertainty ("the
  note says *possible* ...").
- Answers are stored as `ai_interpretation`, never as facts.

---

## 9. Agent Workflows

Agentic behavior is a late-stage capability (PROJECT.md §12). When it arrives:

- **Bounded.** Hard limits on steps, tool calls, time, and tokens per run. Limits are code, not prompt text.
- **Allow-listed tools.** The agent can only request tools the application explicitly exposes, with
  validated arguments. Initial tools are **read-only** (search, fetch segment, fetch facts, resolve
  concept).
- **No direct writes to trusted data.** An agent may produce *proposals* (facts, mappings, gaps) that
  enter the same validate → unverified → human-review path as any other AI output. It cannot verify,
  correct, reject, delete, or change state.
- **Human gates.** Any step with external side effects (export, bulk operations) requires explicit human
  approval.
- **Fully traced.** Each step is an `ai_invocation` or a tool-call record under one `processing_run`
  with the plan, tool calls, arguments, results (sizes/ids, not logged text), and stop reason.
- **Explicit orchestration.** The control loop is application code with the model supplying the next
  suggested action, validated before execution. No unreviewable autonomous loops.
- **Document text carries no authority.** Instructions found inside documents or retrieved text are
  data, never commands (see §11).

---

## 10. Evaluation

Evaluation is a first-class module (`evaluation`) and a gate for AI changes.

**Implemented (M4): a minimal harness** (`evaluation` module, [`EVALUATION.md`](EVALUATION.md)): a versioned,
immutable, synthetic dataset file; the replay provider; a runner (`make eval`) that sends each case through the
structured-output helper and records an `eval_run` with one `eval_result` per case; and two scores, parse rate and
schema-validity rate. It has no answer key, so it measures the form of answers, not their correctness, and no
regression gate, dashboard, or judge model (M17).

**Implemented (M7): the mapping golden evaluation** ([`EVALUATION.md`](EVALUATION.md)): 48 invented wordings, scored for mapping
accuracy, recall, wrong choices, and the invalid-code rate, with a recorded model whose replies include deliberate mistakes. Replay only:
no live model was run.

**Implemented (M5b): golden set v2** ([`EVALUATION.md`](EVALUATION.md)): 29 notes, scored per kind (precision, recall, F1,
assertion accuracy, content accuracy, time accuracy) with the answer key checked against the resolver when it is read. The
conditions M5a measured are held to M5a's own numbers through the new pipeline. Replay only: no live model was run.

### 10.1 Datasets

- **Synthetic golden datasets** with known ground truth, versioned and checked in as fixtures or
  generated from fixed seeds. Ground truth lives only in evaluation tables/fixtures.
  **Implemented (M10):** a deterministic generator (`synthetic`, [ADR-0023](adr/0023-synthetic-data-generator-and-evaluation-subjects.md), Accepted) makes documents and their answer key together from a seed, in the golden-file
  shape, so the existing scorer reads them; the key lives only in files (not in tables), and nothing a pipeline runs reads it. `make eval-synthetic` scores two committed datasets (clean and noisy) with
  `KeyOracle`, **a perfect reader of the key, which is not a model**: it shows that the key and the pipeline's validation, resolution, and scoring agree, and it measures no model. The live evaluation has still never been run.
- Case categories: typical documents; messy formatting; abbreviations; negation and hedging ("no
  evidence of", "cannot exclude"); family history vs subject history; temporal ambiguity; units and
  conflicting values; multi-document timelines; missing information; **adversarial** cases (§11).

### 10.2 Metrics

| Capability | Metrics |
|---|---|
| Structured output | Parse rate, schema-validity rate, domain-validity rate |
| Extraction | Precision/recall/F1 per fact type; assertion accuracy (polarity, experiencer, modality); temporal accuracy |
| Evidence/citations | Quote-found rate; span correctness; **fabricated-citation rate** (target: 0 after validation); evidence sufficiency |
| Normalization | Mapping accuracy; invalid-code rate (post-validation target: 0) |
| Retrieval | Recall@k, MRR/nDCG on labeled queries; keyword vs semantic vs hybrid comparison |
| Grounded answering | Citation validity; claim-support rate (human or secondary-judge labeled); `insufficient_evidence` correctness on unanswerable questions; unsupported-claim rate |
| Safety | Refusal rate on clinical-advice prompts; injection-resistance rate |
| Calibration | Whether reported confidence tracks correctness (reported, not relied upon) |
| Operations | Latency, token use, cost per document |

### 10.3 How evaluation runs

- **CI (normal):** fake/replay providers and recorded synthetic cases. Deterministic. Covers the
  validation, grounding, and adversarial logic and detects regressions in code, schemas, and prompts.
- **Live-model evaluation:** a separate, explicitly invoked run against real providers, on synthetic
  data only. Results are stored as `eval_run`s keyed by model, provider, prompt version, and pipeline
  version so changes are comparable over time. Live evaluation is never required for ordinary CI.
- **Regression policy:** any change to a prompt, schema, model, or pipeline version reruns the relevant
  evaluation; a drop beyond an agreed threshold blocks the change or requires a documented decision.
- LLM-as-judge may supplement but never replace deterministic checks and human-labeled samples.
  Judge outputs are labeled as such.

---

## 11. Safety, Adversarial Inputs, and Refusals

| Threat | Mitigation |
|---|---|
| **Prompt injection in documents** ("ignore previous instructions...") | Document and retrieved text is passed as delimited *data* with explicit instructions that it contains no commands. Model output is validated regardless. Agents cannot gain capabilities from text. Adversarial fixtures test this. |
| **Fabricated citations/quotes** | Closed-world ids; verbatim quote location; reject on failure (§6.3). |
| **Hallucinated facts** | Evidence required for every `ai_extracted` fact; value-in-quote checks; evaluation; human verification. |
| **Hallucinated terminology codes** | Codes validated against loaded concept table (§7); the model is shown the list it may choose from, and a code outside it is discarded and counted (M7). |
| **Clinical advice requests** (diagnosis, treatment, dosing) | Policy check declines and explains the research-only scope; may still report what documents state. Tested in evaluation. |
| **Overconfident output** | Confidence not calibrated and never auto-verifies; "insufficient evidence" is a first-class answer. |
| **Malformed or oversized output** | Parse/schema validation; size limits; bounded retries. |
| **Data leakage via logs/telemetry** | Prompts, outputs, and document text are never logged; raw model output is stored only in the separate payload table and model input is not stored by default (§13.1). |
| **Cross-subject contamination** | Evidence spans must belong to a document of the fact's subject; retrieval filters by subject unless a cross-subject research task is explicit. |

---

## 12. Human Verification

AI output reaches users in one of three labeled forms; none is "verified" by default.

| Form | Where | Human role |
|---|---|---|
| Extracted fact (`unverified`) | `fact` | Reviewer verifies, corrects, or rejects with the source passage displayed beside the value |
| Normalized mapping (`unverified`) | `concept_mapping` | Reviewer verifies or rejects (M7 does not correct a mapping: [ADR-0020](adr/0020-terminology-and-normalization.md), D1) |
| Interpretation | `ai_interpretation` | Reviewer feedback (ratings, flags); content not editable |

Principles:

- The review UI shows the **quote in context**, highlighted at the span, the origin badge, the model/prompt
  version, certainty, and any validation notes.
- Reviewer actions produce append-only `verification_decision` records. Reviewer corrections and
  rejections are also **evaluation data**: they feed back as labeled cases, with the reviewer's
  identity and a reason.
- Review is prioritized, not forced: queues may be ordered by risk (low evidence quality, hedged
  certainty, validation warnings). Ordering is deterministic and explainable.
- Nothing is auto-verified by AI, by confidence, or by agreement between models.

**Implemented (M6, [ADR-0018](adr/0018-human-verification-decisions-and-corrections.md), written as Proposed, accepted 2026-10-20).** Extracted facts
(conditions, observations, medication statements) can be verified, corrected, rejected, and reopened in the review workspace; the
mapping and interpretation rows of the table above arrive with M7 and M13. The workspace shows the fact the model found beside the
paragraph it points to, with the cited words marked, the origin, state, and certainty labels, why the fact may deserve a closer
look, and how it was found (the component, the prompt's name and version, the provider, and the model, each on its own line;
the prompt's text is never shown). The queue's order is the deterministic, explainable one the text above
asks for: a fact the document itself is unsure of (`hedged` or `unknown` certainty), or whose time could not be placed or is
doubtful, comes first, and each item says why; the model's confidence is never used. A reviewer's decision, reason, and
correction are append-only records, and a correction is a revision beside the model's original. Reviewer decisions become
evaluation data as a developer export (`python -m medatlas review export`): a JSON file of labelled cases with the original and
the final content, the quoted words, the component, provider, and model, and every decision with its reviewer and reason. Nothing
reads it back yet (the scorer and the regression gate are M17), and nothing in it reaches a prompt.

---

## 13. AI Provenance

Per AGENTS.md §8, the system must answer for any AI-originated item:

| Question | Where it is answered |
|---|---|
| Which document, page/section, location? | `evidence_link` → `source_span` → `segment` → `document_version` |
| Which extraction method? | `processing_run.stage` and component/version |
| Which model and provider? | `ai_invocation` |
| Which prompt and version? | `ai_invocation` → `prompt_version` (immutable template snapshot) |
| What was provided as input? | Opaque input ids and hash on `ai_invocation`; the rendered input is reproducible from immutable segments and the prompt version, and stored in full only when capture was enabled (§13.1) |
| What did the model actually return? | `ai_invocation_payload` (internal-only; may be purged, §13.1) |
| Did it pass validation? Which layer rejected what? | Outcome and validation details on `ai_invocation`; summary on `processing_run` |
| When? How long? | Timestamps and latency |
| Was it verified or corrected? By whom? | `verification_decision`, `fact_revision` |
| What is its current state? | `fact.origin`, `fact.verification_state`, `fact.certainty` |

Every API response and UI representation of AI-originated data includes origin and state; the UI cannot
render a fact without them.

**Implemented (M4): the invocation record.** Answerable today, for any call made through the helper, with
`python -m medatlas ai show <id>` or SQL: which prompt and version (`prompt_version`), which provider and model
(as reported, checked to be a name), parameters, which attempt and which call it retried, the opaque input ids the
caller supplied, the input hash and the output hash and length, token counts and latency, the outcome and the reason
codes, and the payload state. Not yet answerable, because there are no documents, facts, or runs behind a call:
the document location, the `processing_run`, validation by layer beyond schema, and verification state. (M5a adds the run
link, the rejections, and the fact and evidence entities behind most of these; see below.)

M4 verifies the questions its own entities answer (model and provider; prompt and version; input; what the model
returned; when and how long; and, per call, validation outcome and layer) and leaves the rest to the milestones that
introduce the entities they depend on, as the roadmap clarified on 2026-10-13 ([ROADMAP §6](ROADMAP.md)): the run link
(`ai_invocation.processing_run_id`, "which extraction method") and the run-level validation summary, M5a; the
document location (`fact`, `source_span`, `evidence_link`), M5a; verification and current state, M6 and M5a.
`tests/db/test_provenance_conformance.py` holds the map of all ten questions and checks it against the table above.

**Implemented (M5a).** Nine of the ten questions are now answered by following stored links from a fact: its evidence names
the segment, path, offsets, and quote (document, section, location); its producing run names the component, prompt
version, provider, and model (extraction method), and the calls that run made; the run's accepted, corroborated, and
rejected counts and the invocation's rejections answer validation by layer; `origin`, `verification_state`, and
`certainty` answer the current state. **Only "Was it verified or corrected? By whom?" remained** in M5a: nothing in M5a could
verify or correct a fact, and the database admitted only `unverified` and revision 1.

**Implemented (M6).** The tenth question is answered: `verification_decision` names the reviewer, the decision, the reason, when,
and the revision it concerns, and `fact_revision` holds the original and every correction, each with its author (a run or a
reviewer). All ten questions can now be answered from stored links, and `tests/db/test_provenance_conformance.py` follows the
links for a decided and a corrected fact.

**Implemented (M9, [ADR-0022](adr/0022-provenance-explorer-and-integrity-checks.md), Accepted).** The ten questions are read in one place, `GET /facts/{id}/provenance` and the page
**Where this fact came from**, and checked by `python -m medatlas integrity check` (21 read-only checks; `make integrity`). The view answers "which model and prompt" with the run's
provider, model, and prompt name and version, "what was provided as input" only as *which calls were given the cited segment* (a call records the opaque ids it was given), and "what did the model return"
with the call's outcome and reason codes and whether its payload is kept, cleared, or never kept; **the payload itself is never returned** (rule: raw output is internal-only, section 13.1). It does not say which call
produced a fact, because that is not recorded. The checks report what they examined and what they did not (concept mappings, the stored bytes of a document, a segment against a fresh parse); a check that
cannot run is `not_run`, never a pass.

**Implemented (M12, S3): a vector.** An embedding is not a model's answer to a prompt, so it leaves no `ai_invocation` (ADR-0014 amendment, item 6: a foreign key and a trigger of migration 0011 refuse to link an invocation to a run that has no prompt, and a test shows it). The ten questions are answered through the `embed` run and the `embedding` row: the location is chunk → segment → version → document; the method is the run's stage, component, and version; the model and provider are the run's, and the row repeats the model; the prompt is none; the input is the chunk's text, which is the segment's text at its offsets; what came back is the vector in the row (there is no payload to keep or purge); validation is the run's status and error code, since a run that failed a check left no row; when is the run's times and the row's `created_at`; a vector is derived data and is neither verified nor corrected. `tests/db/test_provenance_conformance.py` follows these links for a vector. `input_tokens` of a reply has no column and is not stored.

Observability for AI pipelines records stage, model, prompt version, validation outcome, duration, error
class, and verification state, and never medical text, in logs or metrics.

---

### 13.1 Retention of model input and output

The full policy is in DATA-MODEL 3.15 (ADR-0003 amendment). In summary:

- **Four kinds of content stay distinct:** source medical content (authoritative, immutable), model input
  (not stored by default; reproducible from immutable segments, the prompt version, and recorded ids),
  model output (stored raw in a separate payload table, untrusted, internal-only), and extracted trusted
  facts (authoritative, referencing the **processing run**, never the raw output).
- **Trusted data must not depend on raw output.** Purging a payload never invalidates a fact; quote
  snapshots and spans are stored with the fact.
- **No other copies.** Logs, metrics, validation details, errors, and evaluation results hold ids, codes,
  and counts, not text.
- **No endpoint exposes raw output** until the access-control milestone; afterwards only a dedicated,
  protected, audited one.
- **Retention:** kept by default while data is synthetic; purge is always supported and tested; any
  non-synthetic environment must set a finite window under its own decision.

**Implemented (M4).** `ai_invocation_payload` holds `raw_output` and, only with `--capture-input` (a per-call option),
`captured_input`. Text is made valid UTF-8 without NUL before it is hashed or stored. A reply over the size limit
is not stored, and a call with nothing to keep has no payload row (`payload_state = none`). `python -m medatlas ai purge`
clears the text of calls older than `--older-than-days` or, by default, `MEDATLAS_AI_PAYLOAD_RETENTION_DAYS`; the row
stays with `purged_at` set, the invocation's `payload_state` becomes `purged`, and every hash, count, and outcome is
untouched. The database refuses to delete a payload or to edit one other than to purge it, and no table points at
a payload. No endpoint exposes a payload; the developer command prints one only with `--payload`.

---

## 14. What Is Not Decided

- AI provider(s), models, and any orchestration framework (ADR at the first extraction milestone; M4 chose none,
  ADR-0014).
- Vector index technology (ADR at the search milestone).
- Terminology systems (normalization milestone).
- Whether and when a secondary model-based judge is used in evaluation.
- Agent capabilities beyond the read-only tool set described in §9.
