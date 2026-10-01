# ADR-0003: AI output trust boundary: application-located evidence

**Status:** Accepted (2026-10-01, confirmed by the project owner)

## Context
AGENTS.md §8 treats AI output as untrusted. Language models are unreliable at character offsets and can
fabricate quotes, citations, and terminology codes. Evidence must be checkable.

## Decision
- The model supplies **quotes and ids**; deterministic code locates quotes verbatim in the provided
  source text (narrow whitespace normalization only, no fuzzy rescue), computes offsets, and creates
  evidence spans. Not found means rejected.
- Citations are **closed-world**: only ids included in the prompt are valid.
- Terminology codes are validated against loaded concept tables; unknown codes are discarded.
- Per-proposal validation: one bad proposal does not discard valid ones; rejected proposals are kept in
  invocation records for evaluation.
- Model confidence is stored but uncalibrated and never auto-verifies anything.
- The `ai` module is domain-free; prompts and schemas are authored in domain modules and registered
  with it.

## Consequences
- Fabricated evidence cannot enter the database; fabricated-citation rate is measurable and targeted at zero.
- Some correct but paraphrased quotes are rejected (lower recall); prompts must request verbatim quotes.
- Citation validity does not prove the claim is entailed; that remains an evaluation and human concern
  (stated in AI-ARCHITECTURE §8.3).

## Alternatives considered
- **Trust model-provided offsets:** frequently wrong; creates unverifiable evidence.
- **Fuzzy quote matching:** can rescue fabricated or altered quotes; rejected for safety.

## Amendments

### 2026-10-01: retention of model input and output
*Status: Accepted (follows the preferences set by the project owner).*

- Source medical content, model input, model output, and extracted trusted facts are four distinct kinds
  of content. Raw model output is untrusted and **never a data source**.
- Model input is **not stored by default**; it is reproducible from the prompt version, opaque input ids,
  the selector's component version, and immutable segments, with a stored hash. Full capture is an explicit
  per-run opt-in.
- Raw output lives in a separate `ai_invocation_payload` table, internal-only, with no HTTP exposure before
  the access-control milestone. Validation details, logs, metrics, and errors carry ids and codes, never text.
- Trusted data references the `processing_run` (one model and one prompt version per run), never the
  payload, so a payload can be purged without invalidating any fact. Retained by default while data is
  synthetic; purge is always supported; non-synthetic environments must set a finite window under their own
  decision. Detail: DATA-MODEL 3.15.
