# ADR-0020: Terminology and normalization: coding systems, mappings, and a stage that matches by rule before it asks a model

**Status:** **Proposed** (written 2026-10-20 in M7). It has **not been accepted**: only the project owner accepts an ADR, and no one
has accepted this one. The owner answered one question before the work started, which terminology to load (*Terminology content*,
below), and on 2026-10-21 gave **answers to the five open decisions D1 to D5, recorded at the end** (D5 only conditionally, with the
licence question still open). Those answers say what the owner wants built and documented; they are not an acceptance of this
document. It refines ADR-0002 and ADR-0018 and changes neither. It is the ADR the M7 roadmap entry asks for ("selection and licensing
by ADR").

## Context
M7 maps the words a fact uses (a condition, an observation's name and unit, a medication statement's substance) to standard concepts
without replacing them. The roadmap, DATA-MODEL 3.12, and AI-ARCHITECTURE 7 fix the principles: the original wording is kept and
normalization adds, never replaces; mappings start `unverified` and use the verification vocabulary; a concept is loaded reference
data and is never created by a model; an AI-suggested code that is not in the loaded terminology is discarded and counted;
deterministic matching comes first; units and values are deterministic code, never model arithmetic.

What those documents leave open, and this ADR decides:

1. **Which terminology is loaded**, under what licence, and what the repository may contain.
2. **What a mapping attaches to**, and what happens to it when a fact is corrected.
3. **How matching works**, where a model takes part, and what stops it from inventing a code.
4. **How a mapping is reviewed**: the target of a decision, and whether a mapping is corrected.
5. **How units are normalized**, and what is stored.
6. **What a run of the stage is**, and what asking again means.

## Decision

### Terminology content (answered by the owner, 2026-10-20: "Local sample + UCUM units")
The repository ships **two files and a loader, no third-party text and no licensed vocabulary**; the second file lists third-party
*codes* (UCUM's), which is why it is treated as licensed (see *Licence and safety*).
- `backend/fixtures/terminology/medatlas-sample-1.json`: system `medatlas-sample` version `1`, kind **`local_sample`**. 47 concepts
  (21 conditions, 17 observations, 9 substances) with codes **invented for MedAtlas** (`COND-`, `OBS-`, `SUBST-` and a slug), their
  display texts, and the synonyms a careful reader would accept. It stands for no standard and says so in its name, its licence note,
  and every screen that shows it. A mapping to it says what the sample file says, never that a standard code applies.
- `backend/fixtures/terminology/ucum-2.2-s1.json`: system `ucum` version `2.2-s1` (UCUM 2.2, our subset number 1), kind
  **`external_subset`**. 52 units of common use, by their UCUM codes (the case-sensitive form), each with a display name and
  spellings written for MedAtlas. No text of the UCUM specification is copied. **The codes are UCUM's, which is copyrighted and
  licensed (below); the display names and spellings are ours.** (The file was first labelled `2.1-s1`; the label was corrected to the
  version of the official table that was actually read.)

**Licence and safety.** The sample is ours to ship. **UCUM is not.** The licence was read on 2026-10-21 (not when this ADR was first
written, when the page could not be reached), through a subagent that fetched https://ucum.org/license and returned its text; the
quotations below are as it returned them, and this session did not open the page itself. The licence is the Regenstrief Institute's,
labelled "Version 1.1, June 2024" while its preamble says "Version 1.0". This is not legal advice. What it says:
- The Unified Code for Units of Measure is "copyright ©1999-2024, Regenstrief Institute, Inc. All rights reserved."
- The grant is "worldwide, non-exclusive, no-charge, royalty-free, **revocable**", to reproduce, display, perform and distribute "the
  Work" and to use it to develop software that interoperates with it. The Licensor may stop distributing the Work or offer it under
  other terms.
- Conditions include: no use that "expressly or implicitly change[s] its meaning", no "add, delete, or modify the Work's content
  including field names, field contents, descriptions, and comments", and no Derivative Works. Whoever "reproduce[s] or distribute[s]
  copies of the Work in its entirety" must provide a copyright notice, a notice that refers to the licence, one that refers to the
  disclaimer of warranties, and the licence's text or URL.
- "Work" is the UCUM "including the UCUM Specification, in any form". The licence **does not say** whether using unit codes as the values
  of a data file, or sharing a subset with names of our own, is within the grant or is "adding" content. That is **not settled**.
- A page about a review of the licence (https://ucum.org/survey) returned 404 when fetched, so whether the terms are about to change
  is **not known**.

So the file now carries the copyright notice and the licence link in its `license_note` (shown on the Terminology page), and the
repository **stays an internal project's repository**: nothing here approves sharing it, or the file, beyond the project, and no legal
review has taken place. **No licensed vocabulary (SNOMED CT, LOINC, RxNorm, ICD) is in the repository and none may be added by an agent
from memory.** A code in a terminology file is taken from the official distribution by a person who has the right to use it, never
typed from recollection. The owner may load such a subset with `python -m medatlas terminology load --file PATH` from outside the
repository; the loader treats it like any other file, and its `kind` and `license_note` say what it is.

**Provenance of the 52 codes (a deviation from the rule above, stated plainly).** They were **written by an AI agent from general
knowledge** during M7, not copied from the distribution by a person with the right to use it. They were afterwards compared, code by
code, with the list in the official machine-readable table `ucum-essence.xml`, whose root element reads `version="2.2"
revision="N/A" revision-date="2024-06-17"` (read through a subagent, on 2026-10-21; this session did not read the file itself), and
all 52 were found there. **That is a comparison of code strings with a list, not a check against UCUM's full grammar, and not a
person's review.** The display names and spellings were not compared with anything: they are ours. What they say about each unit
(that `mg/dL` is a milligram per decilitre) is ordinary arithmetic on SI prefixes, and the conversion table is checked by a test that
derives each factor again from the prefixes (the table is described under *Units*).

**Format and rules.** A file is one version of one system: a header (`code`, `version`, `name`, `kind`, `license_note`) and concepts
(`code`, `display`, `domain`, `synonyms`). Loading is idempotent and append-only: the same file again changes nothing, and a file
under a loaded `(code, version)` with different content is **refused** (a change is a new version). A file is refused whole if two
concepts share a code, or if two concepts of one domain would share a *term* (then a match would be a choice). Only the **latest
loaded version of each system** is used for matching and shown to a model.

### The schema (migration 0016)
`terminology_system` (code, version, name, kind, licence note, content hash), `concept` (system, code, display, `domain` in
`condition | observation | substance | unit`), `concept_term` (each concept's display text, its code, and its synonyms, with the
normalized form it is compared by), and `concept_mapping`. This is **one table more than the roadmap lists** (`concept_term`): matching
by synonym needs an indexed lookup, and an array on `concept` would not let the database keep "a term names one concept per system
and domain". The three reference tables are immutable (update and delete are refused).

`concept_mapping` is `(fact, revision, field, concept, method, run, state, last decision)`. `field` is one of `condition_text`,
`observation_name`, `observation_unit`, `medication_substance`. The database holds that the fact is of the field's kind, that the
revision exists, that the concept's domain is the field's domain, that the run is a `normalize` run of the version the fact comes
from, one mapping per wording of a revision, and that a mapping changes only in its state. **A mapping is never the fact's meaning:** it
is read beside the fact's own words (which are in `fact_condition`, `fact_observation`, and `fact_medication_statement` and are not
touched), it starts `unverified`, and no response of the fact API carries it (ADR-0017 and ADR-0018 D1 stand).

### What a mapping attaches to
**A revision of a fact**, so it can say which words it was made for. A fact corrected later has a newer revision with the reviewer's
words; the old mapping stays, **attached to the revision it was made for**, and the new wording is mapped by the next normalization.
Nothing remaps, moves, or reassigns a mapping when a fact is corrected (D2). Every mapping the API returns carries its
`revision_number` and the fact's `current_revision_number`; where the first is lower, the screens mark it as an **earlier revision**
(a badge and a sentence, in the lists and on the review page), so a mapping of old words is not taken for a mapping of the fact as it
stands.

### Matching: rules first, then a model that can only choose from a list
The `normalize` stage (component `normalize_terms`, a two-phase stage like `extract`, ADR-0013) reads the wordings of the current
revision of each fact of a version that is not rejected and has no mapping yet, and for each:
1. **Compare** its normalized form (Unicode compatibility form, case-folded, whitespace collapsed; for a unit, all whitespace
   removed) with the terms of the concepts of the field's domain. One concept whose display text or code it equals is an **`exact`**
   match; one whose listed synonym it equals is a **`rule`** match. **More than one concept is "ambiguous" and maps nothing.**
2. Put the rest to a model, **only for conditions, observation names, and substances**: a unit is a small closed set the rules cover,
   so a model adds risk and nothing else (D3). The prompt (`suggest_concepts` v1) shows the model **every concept of the domain**
   (system, code, name; at most 300, else the run fails `limit_exceeded` rather than showing part of the list) and up to 40 wordings,
   as data, and asks for a system and a code or `null`. Retrieval over a long list is embedding-based mapping, which the roadmap puts
   out of scope.
3. **Validate every reply deterministically**: a label it was not shown is a fabricated reference (`unknown_item`); a label answered
   twice is `duplicate_item`; a system without a code or a code without a system is `incomplete_concept`; a pair that is not a concept
   in the list it was shown is `concept_not_found`. **A code the model made up is discarded and counted** (the run's `proposals_rejected`
   and a row in `ai_invocation_rejection`, by position and reason code, never by its words) and is never stored, shown, or looked up
   elsewhere. "No concept" is an answer, not a rejection; the wording stays unmapped.

An accepted model suggestion is a mapping with method `ai_suggested` and state `unverified`. As with extraction, a run is all or
nothing: if any batch gets no usable reply the run fails and stores nothing. A wording that already has a mapping is left alone and
never overridden; a decision is never touched.

### Units
A unit wording is mapped, by the rules only, to a UCUM unit concept. **A converted number is computed when it is read and is never
stored** (DATA-MODEL 3.6, rule 6): for a unit mapping onto a UCUM unit that is in the documented table, the mapping response carries
`quantity`: the stated number multiplied by an **exact decimal factor** into the canonical unit of its dimension (`mg/dL` to `g/L`,
`mmol/L` to `mol/L`, and so on), together with **what it was computed from** (`source_value`, the number as the document states it,
and `source_unit`, the unit code the wording was mapped to), so the screens show "90 mg/dL = 0.9 g/L" and never the result alone. The
fact's own number and unit are not replaced anywhere. **A mapping a reviewer rejected carries no `quantity`:** they said the unit does
not fit the wording, so the number stays as stated. For an unverified or verified mapping it is shown, beside the mapping's state,
and the text says it is only as reliable as the unit match. The table converts **within a dimension only.** Mass concentration is **not** converted to amount
concentration: that needs the molar mass of what was measured, which is knowledge about the substance and not about the unit. A
unit with an offset or no fixed factor (a temperature, an enzyme activity, a percentage) is mapped and left as stated. A result that
cannot be written exactly is not shown. **Being in the table does not make a factor right**: a test takes each of the 36 unit codes
apart into SI prefixes and atoms (the litre as a cubic decimetre; the international inch, foot, and avoirdupois pound), derives the
magnitude and dimension again without reading the table, and requires the same factor and the same dimension as the canonical unit
of its row. That oracle does not read the official UCUM definitions; it relies on the SI prefixes and those three international
definitions.

### Reviewing a mapping
`verification_decision` gains a second target by migration, as DATA-MODEL 6 planned: a nullable `concept_mapping_id` beside `fact_id`,
a check that exactly one is set, the revision only for a fact. Numbering is per target; a mapping points at its latest decision by the
same composite foreign key and deferred checks as a fact; a decision starts from the target's state. **A mapping is verified, rejected,
or reopened, and not corrected**: choosing another concept is not built (D1), so a wrong mapping is rejected and the wording stays
unmapped (for good at that revision: see the limitation below). The review queue puts what a model suggested first, then what a synonym matched, then what matched the concept's own words,
and shows the method with each item, so the order can always be explained; the decision number is carried on the review item only.
"Verified" means a reviewer confirmed that the concept fits the wording in the document. It never means the statement is true.

**A known limitation of this choice (accepted by the owner, D1).** A mapping is unique per `(fact, revision, field)`. Normalizing
never overrides or repeats an existing mapping, and a rejected mapping is still a mapping. So **once a mapping is rejected, that
wording of that revision of that fact is not mapped again**: not by asking again, not with another model, not after more terminology
is loaded. "The wording stays unmapped" means unmapped for good at that revision. The only path to a new mapping is a **new
revision of the fact**, which happens when a reviewer corrects the fact's own words (M6); the next normalization then maps those
words, and the rejected mapping stays, attached to the revision it was made for. A reopened mapping returns to `unverified` and may
be verified or rejected again; it never changes its concept. The schema is not changed and the uniqueness is not relaxed to remove
this; doing so (or building mapping revisions, D1's alternative) is a design of its own.

### What asking again means
A run is identified, as before, by stage, version, component, provider, and model; the **component version also carries a digest of
the terminology in use** (which systems, which versions, which content) **and a digest of the wordings it would read** (which facts,
not rejected, at which revision). So asking again with the same code, model, terminology, and facts returns the run that exists;
asking again after a system has been loaded, **or after a fact was corrected (or a rejected one reopened)**, queues a new run that maps
what is still unmapped. A run queued before either changed and executed after fails `component_unavailable` and is asked for again,
as with a worker set up with another model.

*Found while applying the owner's answers (2026-10-21).* The first version of this digest covered the terminology only. Then a fact
corrected after it was normalized could not be mapped with the same model: "Match again" returned the run that existed and did
nothing, so the "new fact revision" that D1 names as the way to a new mapping was a way in name only. The wordings digest closes it;
a test pins both halves (nothing changed: the same run; a correction: a new one).

### Privacy and safety
The model is shown the concepts it may choose from and the **wording of facts**, never the note. A wording is still document
content, so the rule of ADR-0016 holds: with a real provider it leaves the machine, and only synthetic documents may be used. Wordings
and reasons are never logged; responses that carry them are `private, no-store`. Nothing in this stage diagnoses, advises, or turns
a match into a claim about a person.

## Consequences
- The database refuses a mapping to a concept of the wrong domain, a mapping that is verified without a decision, a decision that
  starts from the wrong state or skips a number, a correction of a mapping, a mapping from another version's run, and any change to
  loaded terminology. Application code decides what a match is and what a reviewer may do.
- Migration 0016 changes no existing row, and a fact's decisions behave exactly as before; a test upgrades a populated 0015 database.
- `fact_revision` and the fact API are untouched. A mapping is read through its own endpoints.
- A model that is wrong in a plausible way (the nearest concept, a broader one) is **not** stopped by validation: the code exists, so
  it is stored `unverified` and a person decides. The golden evaluation measures how often a recorded model does this; it cannot
  measure a real one until a provider is run (the live evaluation is still not run, M5b D3).
- The local sample is not a standard: mapping to it demonstrates the mechanism and its safety properties, not interoperability.
- A fact corrected after it was normalized shows its old mapping against its old words, **marked as an earlier revision**, until it
  is normalized again; then both are listed, each against its own revision.
- A rejected mapping blocks its wording for that revision for good (see *Reviewing a mapping*). A person who wants a different
  concept has no way to choose one in M7: the fact must be corrected, or the limitation lifted by a later decision.

## Alternatives considered
- **Real subsets of other vocabularies in the repository** (for example ICD-10-CM): closer to standard concepts, but needs a licence
  check per system and every code taken from an official file; rejected for M7 by the owner's choice, which kept only the UCUM units
  (and, as it turned out, the UCUM licence is not settled either).
- **Codes typed from memory** into a sample: rejected outright; a wrong code that looks real is worse than a plainly local one.
- **A model that proposes codes freely**, validated afterwards: the model cannot know invented codes, and for a real vocabulary it
  would invent plausible ones. Showing it the list and validating against the same list gives the safety property without relying on
  its memory.
- **Embedding or retrieval-based candidates:** out of scope (roadmap); it is also why the list has a limit.
- **Mapping to the fact, not to a revision:** simpler, but a correction would silently change what an existing mapping describes.
- **Remapping on correction:** needs a stage run (a model call) inside the decision's transaction, or a second code path for rules
  alone; deferred (D2).
- **Storing a converted value:** it is a pure function of two stored values, and a stored copy could disagree with them.
- **Converting mass to amount concentration with a per-analyte table:** knowledge about substances; out of scope and a source of
  confident wrong numbers.
- **A separate decision table for mappings:** the roadmap says to extend `verification_decision`'s target; one table keeps one
  numbering rule and one history.

## Decisions of the project owner (answered 2026-10-21; this ADR is still Proposed)
The owner answered these in a message of 2026-10-21. The answers say what is to be built and documented; **they do not accept the
ADR**, whose status stays `Proposed` until the owner accepts it.

| # | Question | What was built | The owner's answer (2026-10-21) |
|---|---|---|---|
| D1 | May a reviewer *correct* a mapping, by choosing another loaded concept? | **No.** A mapping is verified, rejected, or reopened. | **Keep it.** Mappings cannot be changed to another concept; the decisions stay `verify`, `reject`, `reopen`; no `corrected` state and no editing workflow. **The limitation is to be stated plainly** (after a rejection, that wording of that revision cannot be mapped again; a new fact revision is the path), in this ADR and in the Playbook. No schema change, no relaxing of the uniqueness. |
| D2 | What happens to a mapping when the fact is corrected? | It stays, attached to its revision; the new wording is mapped when the version is normalized again. | **Keep it.** A mapping stays with the revision it was made for and is never silently moved. The screens must identify the revision and **distinguish a historical mapping from the fact's current revision** (done: `current_revision_number` and the "Earlier revision" mark). |
| D3 | Should a model ever be asked about a unit? | **No.** Units are matched by rules only. | **Keep it.** No model assigns or converts a unit. Pinned by tests on the domains asked about, the shape of the reply, the prompt, and the recordings. |
| D4 | Is showing a computed converted value acceptable, and is the table the right size? | **Yes**, computed on reading, within one dimension, 36 units, exact. | **Keep it, converting at read time only**, never storing a converted value, with source and target shown. Not valid merely because a code is in the table: each factor is derived again by a test. A rejected unit mapping gets no conversion (a defect found while checking this). |
| D5 | The UCUM licence (and any real subset the owner loads) | The file ships codes and our own names and spellings; no specification text. | **Accepted conditionally.** Copyright notice and licence link added; the version label corrected to the table actually read (2.2); provenance stated; **the licence interpretation remains unresolved**; the repository stays an internal project's, and public redistribution is **not** approved. No legal approval is claimed. |

**Still open after these answers:** whether the UCUM subset may be shared beyond the project (needs the licence interpretation
settled, by the owner or a lawyer, or a question to the Licensor); whether the licence is about to change (the survey page could not
be read); a person's review of the 52 codes against the distribution; and the acceptance of this ADR itself.

## What would justify revisiting
Authentication and roles (M19), which change who may verify; a milestone that needs a corrected mapping or concept hierarchies (M14);
embedding retrieval (M12), which would lift the limit on the list shown to a model; the evaluation design of M17, which may want
reviewer labels on mappings; a decision to load a licensed vocabulary.
