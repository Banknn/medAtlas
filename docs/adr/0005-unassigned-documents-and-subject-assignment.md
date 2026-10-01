# ADR-0005: Unassigned documents and subject assignment

**Status:** Accepted (2026-10-01, confirmed by the project owner)

## Context
Documents can be ingested before anyone knows whose they are. Facts require a subject, and AI must never
decide subject identity (AI-ARCHITECTURE §5.2). We need a safe way to retain the source without letting
subject-dependent workflows run, and a clear rule for fixing wrong assignments.

## Decision
- A document has one of two states: `unassigned` (no subject) or `assigned`. There is no `proposed`
  state; no AI or pipeline step suggests subjects.
- An unassigned document is fully retained (bytes, hash, version, metadata) and may be viewed, downloaded,
  and **parsed** (deterministic and subject-independent). Every stage or workflow whose output is
  attributed to a subject or enters subject-scoped retrieval is blocked: extract, normalize, chunk, embed,
  answering and agent work over its content, timeline, and export.
- Assignment is an explicit user action recorded in an append-only `document_subject_assignment` history
  (previous subject, new subject, user, time, reason; reason required for reassignment).
- Reassignment is allowed only while **no subject-attributed derived data exists** for the document (no
  facts in any state, chunks, embeddings, or evidence links). Afterwards it is unsupported; the remedy is
  to ingest the bytes again under the correct subject. Returning to `unassigned` is unsupported.
- The system never infers, suggests, or silently changes subject ownership. Every ownership change is an
  explicit user action recorded in the history.

## Consequences
- Wrong-subject contamination of facts and retrieval is prevented structurally, not just by convention.
- A wrongly assigned document with derived data cannot be fixed in place; re-ingesting duplicates source
  bytes (acceptable for a research platform).
- A "move and re-derive" workflow and subject suggestion are unscheduled and would need their own decisions.

## Alternatives considered
- **Allow reassignment with automatic fact rejection:** complex, and rewrites the meaning of verified data.
- **Allow extraction without a subject, attach later:** facts would exist without a subject, breaking the
  fact model's core invariant.
- **AI-suggested subjects:** violates the rule that AI never decides identity; unscheduled.
