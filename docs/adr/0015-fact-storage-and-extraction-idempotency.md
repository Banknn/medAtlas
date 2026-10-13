# ADR-0015: Fact storage, evidence, and idempotent extraction

**Status:** Accepted (2026-10-14, confirmed by the project owner, with the identity decision below chosen by the owner:
option B). Written as Proposed in M5a. It refines ADR-0002 and ADR-0003 and does not change them.

## Context
M5a stores the first facts: conditions an AI extracted from a parsed document. ADR-0002 fixes the state model
(origin, verification state, certainty, append-only history); ADR-0003 fixes that the application, not the model,
locates evidence. DATA-MODEL 3.5 to 3.9 describe the destination. Re-running an extraction must not duplicate facts.

## Decision
- **Identity and provenance on `fact`; content in `fact_revision` and a typed `fact_condition`.** `fact` holds
  subject, `fact_type` (`condition` only), `origin` (`ai_extracted` only), `verification_state` (`unverified` only),
  the producing `processing_run_id` (an `extract` run, DB-checked through a generated `run_stage` column), and
  `proposal_key`. `fact_revision` holds polarity, experiencer, modality, certainty (enums); revision 1 is the
  original, as extracted. `fact_condition` holds `condition_text`. There is no JSONB, and no `original_wording`
  column: the original is revision 1. Verification, correction, and later revisions belong to M6.
- **Evidence is stored, immutable, and checked by the database.** `source_span` is a range of a segment's text; a
  trigger requires the stored quote to be the exact substring. `evidence_link` ties a fact to a span and to the run
  that found it; triggers require the span to be in the parse that run read and the span's document subject to equal
  the fact's subject. A deferred constraint requires every fact to have revision 1, its condition content, and at
  least one evidence link. All five tables are immutable.
- **The model supplies words; code supplies places.** The model names a segment label and quotes words. A quote is
  accepted only if it occurs **exactly once** in that segment (runs of whitespace may differ; nothing else is
  forgiven). Not found, ambiguous, or an unknown label is rejected, never guessed.
- **Idempotency in the database.** `proposal_key` is a SHA-256 over subject, **document version**, type, normalised
  condition and attributes, and quote; `UNIQUE (subject_id, proposal_key)`. A second run that finds the same thing adds an
  `evidence_link` for its own run (corroboration) and creates no fact; the run counts accepted, corroborated, and
  rejected proposals.
- **Subject rules.** Extraction is refused for an unassigned document (ADR-0005). Reassigning a document is refused
  (`document_has_derived_data`) once a fact cites it; the extract commit re-checks the subject under the document
  lock, so the two cannot race.
- **Rejections are recorded as codes.** Per-proposal reasons (`evidence` or `domain` layer) go to
  `ai_invocation_rejection`; the invocation outcome is `domain_invalid`. No proposal text is stored there.

## Consequences
**Identity (decided 2026-10-14, option B).** A fact is one *mention* in one document version, whatever its wording and
however many places in that version say it. The same words at a second place in the version are more evidence for the
same fact (each place is a `source_span` and an `evidence_link`); they are not a duplicate, and they are not "already
known". Only the same proposal at the same place, listed twice by the model, is rejected (`duplicate_proposal`). The same
words in **another document**, or in a **later version** of the same document, are a different fact: another mention,
possibly of another time, which M5b's temporal context needs to keep apart. Extracting the same version again (another
model, or a new parse of the same bytes) corroborates, because the key has the version but not the parse or the place.
Merging facts across documents or visits is a later, explicit step (it would be a recorded decision), never an accident of
the key. The cost: uploading a corrected file as a new version of a document re-creates its facts for that version.

Other consequences: a prompt injection that makes the model quote the document's own order is stored as an unverified
fact citing those words (a limit, evaluated and documented); nothing can become verified without M6's human decision.
Tables are created only for what M5a uses. The key's composition is in code (`fact/service/proposal_key.py`); the
migration requires only a unique 64-character hex key per subject, so this decision changed no schema.

## Identity options considered (decided: B)
- **A. Wording only, subject-wide** (as first built). Rejected: it merged separate visits into one fact and rejected a
  second mention in the same document, losing its evidence.
- **B. Document version plus wording.** Chosen.
- **C. Normalised-source offsets.** One fact per mention; larger change and offset mapping across parses; can be adopted
  later by a new key version if one mention per fact is needed within a document.

## Alternatives considered
One wide `fact` table with nullable per-type columns (hides domain rules from the database); JSONB content (against
DATA-MODEL 4.8); letting the model give offsets (models get them wrong); fuzzy quote matching (rejected in ADR-0003);
deduplicating in application code only (races).
