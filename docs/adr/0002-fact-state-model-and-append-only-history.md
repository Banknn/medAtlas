# ADR-0002: Fact state model and append-only history

**Status:** Accepted (2026-10-01, confirmed by the project owner)

## Context
PROJECT.md and AGENTS.md require distinguishing source, AI-extracted, normalized, verified, inferred,
uncertain, and missing information. Treating these as one list conflates independent properties (an
AI-extracted fact can also be uncertain).

## Decision
Every fact carries three independent dimensions: **origin** (`ai_extracted`, `rule_extracted`,
`human_entered`, `imported`, `inferred`), **verification state** (`unverified`, `verified`, `corrected`,
`rejected`), and **certainty** (`stated`, `hedged`, `unknown`). Missing information is a separate
record (`information_gap`). Mappings and relations reuse the verification vocabulary. AI-generated
interpretations are a separate entity, never facts. Facts are never deleted or overwritten: corrections
create revisions, rejections keep the record, and `verified`/`corrected` require a `verification_decision`
row enforced by the database. Re-extraction is idempotent and never alters human decisions.
Enumerations contain only values in use and grow by migration.

## Consequences
- Provenance and verification questions are answerable with SQL; the UI can always show all dimensions.
- More columns and constraints than a single status field; state-combination rules must be tested.
- Storage grows with history; acceptable for a research platform.

## Alternatives considered
- **Single status enum:** simpler but cannot represent "AI-extracted and uncertain and verified".
- **Mutable facts with an audit log:** loses the original AI output as a first-class, queryable state.
- **Event sourcing:** more machinery than the problem needs.

## Amendments

### 2026-10-01: inferred facts and human-entered facts
*Status: Accepted (follows the principles set by the project owner).*

- **Inferred facts** are produced only by an explicitly identified processing step of stage `infer`:
  a named, versioned deterministic rule (`derivation_kind = rule`) or an AI-assisted step
  (`derivation_kind = ai`). Every inferred fact references the facts it was derived from, names its method,
  and belongs to an `infer` run. Origin is immutable: an inferred fact never becomes a source fact, and
  verifying one means a reviewer accepts the derivation, not that a source states it. Extraction cannot
  fall back to inference. Cheap, pure derivations are computed at read time and not stored. No milestone
  produces inferred facts yet. Detail: DATA-MODEL 3.6.
- **Human-entered facts** record that a person asserted something (origin `human_entered`, `entered_by`)
  and start `unverified`. Verification is a separate act by a *different* user. Entry is not independent
  verification. In single-user mode they stay `unverified`; self-verification would need a new ADR.
