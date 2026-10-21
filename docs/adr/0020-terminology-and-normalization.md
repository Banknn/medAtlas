# ADR-0020: Terminology and normalization: coding systems, mappings, and a stage that matches by rule before it asks a model

**Status:** **Accepted for D1 to D4, with only the mechanisms and consequences they need (2026-10-21). D5, the choice of terminology
content, and every other part of this ADR are not accepted and stay Proposed.** Written as Proposed on 2026-10-20 in M7. The owner answered
one question before the work started, which terminology to load (*Terminology content*, below), and on 2026-10-21 answered the five open
decisions D1 to D5 (D5 only conditionally, with the licence question still open). The owner then **decided to accept D1 to D4 only,
including only what is necessary to implement them, and to keep D5 and its unresolved UCUM questions separate**. *Scope of the
acceptance*, near the end, says exactly what is covered, what is built and kept but is not accepted, and what is not covered. **The
acceptance is not an approval of D5, of public redistribution of UCUM content, of the 52 codes, of the Thai copy, or of any model's
behaviour, and it is not a legal clearance; it gives no permission to share or redistribute UCUM content.** It refines ADR-0002 and
ADR-0018 and changes neither. It is the ADR the M7 roadmap entry asks for ("selection and licensing by ADR"); **neither half is accepted**:
the selection of the terminology (the owner's choice of 2026-10-20 and the implemented state) stays Proposed, and so does the licensing
half, which is D5 and is still open.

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
*Acceptance (see Scope of the acceptance): none of this subsection is accepted. The sample file, the rule on licensed vocabularies, and the
loader are the owner's choice of 2026-10-20 and the implemented state, and are not part of D1 to D4. The UCUM file, "Licence and safety", and
"Provenance of the 52 codes" are D5: evidence and a conditional answer, not accepted decisions.*
The repository ships **two files and a loader, no passage of third-party text and no licensed vocabulary**; the second file lists third-party
*codes* (UCUM's), which is why it is treated as licensed (see *Licence and safety*).
- `backend/fixtures/terminology/medatlas-sample-1.json`: system `medatlas-sample` version `1`, kind **`local_sample`**. 47 concepts
  (21 conditions, 17 observations, 9 substances) with codes **invented for MedAtlas** (`COND-`, `OBS-`, `SUBST-` and a slug), their
  display texts, and the synonyms a careful reader would accept. It stands for no standard and says so in its name, its licence note,
  and every screen that shows it. A mapping to it says what the sample file says, never that a standard code applies.
- `backend/fixtures/terminology/ucum-2.2-s1.json`: system `ucum` version `2.2-s1` (UCUM 2.2, our subset number 1), kind
  **`external_subset`**. 52 units of common use, by their UCUM codes (the case-sensitive form), each with a display name and
  spellings written for MedAtlas. The file has no definitions or descriptions (its format has no field for them). **The codes are
  UCUM's, which is copyrighted and licensed (below); the display names and spellings were written for MedAtlas by an AI agent**, and
  were compared only with the names and properties of UCUM's table, not with the text of the specification (13 concepts have one
  that equals a plain unit name in the table: see *Provenance*). (The file was first labelled `2.1-s1`; the label was corrected to the
  version of the official table that was actually read.)

**Licence and safety.** The sample is ours to ship. **UCUM is not.** The licence was read on 2026-10-21 (not when this ADR was first
written, when the page could not be reached), through a subagent that fetched https://ucum.org/license and returned its text; the
quotations below are as it returned them. (The page, and the `LICENSE.md` of the official repository's `v2.2` tag, were then read
directly in the post-M7 review of the same day and agree with each other and with the quotations; see
[`../reviews/M7-ucum-licence.md`](../reviews/M7-ucum-licence.md).) The licence is the Regenstrief Institute's, labelled "Version 1.1,
June 2024" while its preamble says "Version 1.0". This is not legal advice. What it says:
- The Unified Code for Units of Measure is "copyright ©1999-2024, Regenstrief Institute, Inc. All rights reserved." (The specification
  page states "Copyright © 1998-2024, Regenstrief Institute, Inc. and the UCUM Organization", so the two official notices differ in the
  first year and in the holder; which one to show is not settled.)
- The grant is "worldwide, non-exclusive, no-charge, royalty-free, **revocable**", to reproduce, display, perform and distribute "the
  Work" and to use it to develop software that interoperates with it. The Licensor may stop distributing the Work or offer it under
  other terms; its section 10.3 adds that doing so "will not terminate this License", and section 10.1 ends the rights of a licensee
  who fails to comply. The text does not otherwise say when or how a grant is revoked.
- Conditions include: no use that "expressly or implicitly change[s] its meaning", no "add, delete, or modify the Work's content
  including field names, field contents, descriptions, and comments", and no Derivative Works. Whoever "reproduce[s] or distribute[s]
  copies of the Work in its entirety" must provide a copyright notice, a notice that refers to the licence, one that refers to the
  disclaimer of warranties, and the licence's text or URL.
- "Work" is the UCUM "including the UCUM Specification, in any form". The licence **does not say** whether using unit codes as the values
  of a data file, or sharing a subset with names of our own, is within the grant or is "adding" content. That is **not settled**.
- A page about a review of the licence (https://ucum.org/survey) returned 404 when fetched (and still did on 2026-10-21), so whether the terms
  are about to change is **not known**; the README of the official repository, at the `v2.2` tag and on `main`, asks users to complete
  that survey to "inform potential changes to the UCUM license", so a review is announced and its outcome is not known.

So the file now carries the copyright notice and the licence link in its `license_note` (shown on the Terminology page), and the
repository **stays an internal project's repository**: nothing here approves sharing it, or the file, beyond the project, and no legal
review has taken place. **No licensed vocabulary (SNOMED CT, LOINC, RxNorm, ICD) is in the repository and none may be added by an agent
from memory.** A code in a terminology file is taken from the official distribution by a person who has the right to use it, never
typed from recollection. The owner may load such a subset with `python -m medatlas terminology load --file PATH` from outside the
repository; the loader treats it like any other file, and its `kind` and `license_note` say what it is.

**Provenance of the 52 codes (a deviation from the rule above, stated plainly).** They were **written by an AI agent from general
knowledge** during M7, not copied from the distribution by a person with the right to use it. They were afterwards checked, code by
code, against the official machine-readable table `ucum-essence.xml`, whose root element reads `version="2.2"
revision="N/A" revision-date="2024-06-17"`. The first check was made through a subagent on 2026-10-21 and was recorded here as "all 52 were
found there"; **that is accurate for only 13 of them** (`%`, `Cel`, `[degF]`, `g`, `[lb_av]`, `m`, `[in_i]`, `[ft_i]`, `L`, `s`, `min`,
`h`, `d`), which are entries of the table. The other 39 (`mg/dL`, `mmol/L`, `10*3/uL`, ...) are not entries: they are built from entries,
with a prefix or a quotient (one, `mL/min/{1.73_m2}`, also carries a braced annotation). The check was made again directly in the post-M7
review of the same day, by a throwaway script that read the table of the official repository's `v2.2` tag (byte-identical to `main`'s):
each of the 52 resolves into entries and prefixes of that table. **That shows each part exists in the table; it is not a check against
UCUM's full grammar, and not a person's review: no person has reviewed the 52 codes or their names.** The display names and spellings
were then compared with the `name` and `property` texts of the table, not with the text of the specification: 13 of the 52 concepts
have one that equals a name in it (plain unit names such as `gram`, `liter`, `percent`) and none equals a property. The file's format
has no field for a definition or a description. So "written for MedAtlas" means written by an AI agent from general knowledge; whether
anything matches the specification's own prose was not compared and is not known. What they say about each unit
(that `mg/dL` is a milligram per decilitre) is ordinary arithmetic on SI prefixes, and the conversion table is checked by a test that
derives each factor again from the prefixes (the table is described under *Units*).

**Format and rules.** A file is one version of one system: a header (`code`, `version`, `name`, `kind`, `license_note`) and concepts
(`code`, `display`, `domain`, `synonyms`). Loading is idempotent and append-only: the same file again changes nothing, and a file
under a loaded `(code, version)` with different content is **refused** (a change is a new version). A file is refused whole if two
concepts share a code, or if two concepts of one domain would share a *term* (then a match would be a choice). Only the **latest
loaded version of each system** is used for matching and shown to a model.

### The schema (migration 0016)
*Acceptance: only what D1 and D2 need of the schema is accepted, and nothing here is accepted as a whole. Accepted: `concept_mapping`
with its identity `(fact, revision, field)` and the revision it is bound to (D2); that a mapping changes only in its state, and only
through a recorded decision, so that no `correct` decision is possible, no mapping is `verified` or `rejected` without a decision, and a
decision starts from the mapping's state and is the next number (D1); the second target of `verification_decision`, numbered per target,
with exactly one target per decision (D1); and the `normalize` stage of `processing_run`, with the wordings digest of the section "What
asking again means" (D1, D2). Built and kept, but not accepted: the other constraints named below (the kind of fact, the concept's
domain, the run of the same version), the terminology digest, and everything about the three reference tables except that a mapping points
at a concept and the rules match against its terms: their content hash, immutability triggers, and loading.*
`terminology_system` (code, version, name, kind, licence note, content hash), `concept` (system, code, display, `domain` in
`condition | observation | substance | unit`), `concept_term` (each concept's display text, its code, and its synonyms, with the
normalized form it is compared by), and `concept_mapping`. This is **one table more than the roadmap lists** (`concept_term`): matching
by synonym needs an indexed lookup, and an array on `concept` would not let the database keep "a term names one concept per system
and domain". The three reference tables are immutable (update and delete are refused).

`concept_mapping` is `(fact, revision, field, concept, method, run, state, last decision)`. `field` is one of `condition_text`,
`observation_name`, `observation_unit`, `medication_substance`. The database holds that the fact is of the field's kind, that the
revision exists, that the concept's domain is the field's domain, that the run is a `normalize` run of the version the fact comes
from, one mapping per wording of a revision, and that a mapping changes only in its state. (Of these, the revision, one mapping per wording
of a revision, and the change only in state are accepted, for D1 and D2; the kind of fact, the concept's domain, and the run of the same
version are built and kept but not accepted.) **A mapping is never the fact's meaning:** it
is read beside the fact's own words (which are in `fact_condition`, `fact_observation`, and `fact_medication_statement` and are not
touched), it starts `unverified`, and no response of the fact API carries it (ADR-0017 and ADR-0018 D1 stand).

### What a mapping attaches to
*Acceptance: accepted (D2).*
**A revision of a fact**, so it can say which words it was made for. A fact corrected later has a newer revision with the reviewer's
words; the old mapping stays, **attached to the revision it was made for**, and the new wording is mapped by the next normalization.
Nothing remaps, moves, or reassigns a mapping when a fact is corrected (D2). Every mapping the API returns carries its
`revision_number` and the fact's `current_revision_number`; where the first is lower, the screens mark it as an **earlier revision**
(a badge and a sentence, in the lists and on the review page), so a mapping of old words is not taken for a mapping of the fact as it
stands.

### Matching: rules first, then a model that can only choose from a list
*Acceptance: only what D3 needs is accepted. Accepted: a unit wording is matched by the rules (an exact or a synonym match) and by
nothing else, so a unit is never shown to a model and a model has no place to answer with one (the kinds a model is asked about exclude
`unit`; the prompt says nothing about units; the reply has no field for a unit or a number); and one check of a reply, that a system and
code pair which is not a concept in the list the model was shown is discarded and never stored (`concept_not_found`), because that check
is what keeps a concept the model was not shown, a unit included, from becoming a mapping. Built and kept, but not accepted: rules first
for conditions, observations, and substances, "more than one candidate maps nothing", the other checks of a reply (`unknown_item`,
`duplicate_item`, `incomplete_concept`) and that each match is judged on its own, the all-or-nothing run, the limit of 300 concepts and
the batch of 40 wordings, the counting and recording of discarded matches, the normalized forms, and the choice of one prompt.*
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
*Acceptance: accepted (D4).*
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
*Acceptance: accepted (D1), except the order of the review queue.*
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
*Acceptance: only the part that D2 and D1 need is accepted: a run of the `normalize` stage is identified so that asking again after a fact
was corrected, rejected, or reopened is new work and not the run that already exists (the wordings digest in the component version). Built
and kept, but not accepted: the terminology digest in the component version, the refusal of a run because loaded terminology changed, and
the wording of the messages. That a run is refused when its recorded identity no longer holds is ADR-0013's rule, not this ADR's.*
A run is identified, as before, by stage, version, component, provider, and model; the **component version also carries a digest of
the terminology in use** (which systems, which versions, which content) **and a digest of the wordings it would read** (which facts of
the version, not rejected, at which revision). So asking again with the same code, model, terminology, and facts returns the run that
exists; asking again after a system has been loaded, **or after a fact was corrected, rejected, or reopened**, queues a new run that
maps what is still unmapped. A failed run does not count, so asking again after a failure also queues a new one.

**When the worker refuses a run (`component_unavailable`).** The worker does the work only if the identity the run was queued under is
still the one it would be queued under now. Before any model call, and before anything is stored, it checks the stage's code version, the
provider and model, the digest of the loaded terminology, the digest of the wordings, and the stored prompt. **If any one differs, the run
fails `component_unavailable`, nothing is stored, and it is not retried by itself.** That is what happens when a worker is started with
another model or an edited prompt, when MedAtlas was updated, when terminology was loaded after the request, and when a fact of the
version was corrected, rejected, reopened, or added after the request. The screen says so with *"The model, prompt, terminology, or
facts have changed since this run was queued, so nothing was matched."* and offers **Try matching again**, which queues a new run under
what exists then. That run can fail for another reason, and nothing here promises that it will not. (The other two stages use the same
code for their own reasons, and their messages are theirs: a parse run fails it when its parser is gone, an extract run when its model,
prompt, or code version differs.)

### Privacy and safety
*Acceptance: not accepted. These safeguards are built and kept, and they are not weakened by being outside the acceptance: D1 to D4 do
not need them, so they are not part of it. They stay bound by the rules that hold without this ADR: ADR-0016 (document text and a real
provider), the security baseline in ARCHITECTURE (a response that carries a reviewer's words is `private, no-store`; such words never
reach an error or a log), AI-ARCHITECTURE (prompts, outputs, and document text are never logged), and AGENTS.md sections 7 and 10. Whether
to record them as a decision of this ADR is a separate decision for the owner (an amendment or an ADR of its own).*
The model is shown the concepts it may choose from and the **wording of facts**, never the note. A wording is still document
content, so the rule of ADR-0016 holds: with a real provider it leaves the machine, and only synthetic documents may be used. Wordings
and reasons are never logged; responses that carry them are `private, no-store`. Nothing in this stage diagnoses, advises, or turns
a match into a claim about a person.

## Consequences
- The database refuses a mapping to a concept of the wrong domain, a mapping that is verified without a decision, a decision that
  starts from the wrong state or skips a number, a correction of a mapping, a mapping from another version's run, and any change to
  loaded terminology. Application code decides what a match is and what a reviewer may do. *(Accepted, because D1 needs them: the refusal
  of a correction of a mapping, of a mapping verified without a decision, and of a decision that starts from the wrong state or skips a
  number. Built and kept, not accepted: the refusal of a mapping to a concept of the wrong domain, of a mapping from another version's
  run, and of any change to loaded terminology.)*
- Migration 0016 changes no existing row, and a fact's decisions behave exactly as before; a test upgrades a populated 0015 database.
  *(Not in the accepted scope: it describes the migration, which is built and tested. How a fact's decisions behave is governed by
  ADR-0018.)*
- `fact_revision` and the fact API are untouched. A mapping is read through its own endpoints. *(In the accepted scope: D2.)*
- A model that is wrong in a plausible way (the nearest concept, a broader one) is **not** stopped by validation: the code exists, so
  it is stored `unverified` and a person decides. The golden evaluation measures how often a recorded model does this; it cannot
  measure a real one until a provider is run (the live evaluation is still not run, M5b D3). *(In the accepted scope only as a limit of
  D3: keeping a unit away from a model does not make a model right. Real-model validation is pending; the golden evaluation is not
  accepted.)*
- The local sample is not a standard: mapping to it demonstrates the mechanism and its safety properties, not interoperability.
  *(Not in the accepted scope: terminology content.)*
- A fact corrected after it was normalized shows its old mapping against its old words, **marked as an earlier revision**, until it
  is normalized again; then both are listed, each against its own revision. *(In the accepted scope: D2.)*
- A rejected mapping blocks its wording for that revision for good (see *Reviewing a mapping*). A person who wants a different
  concept has no way to choose one in M7: the fact must be corrected, or the limitation lifted by a later decision. *(In the accepted
  scope: D1.)*
- The UCUM file is in the repository on an internal-project basis while D5 is open. The accepted decisions do not depend on the answer:
  D4's conversion applies only to concepts of the system `ucum`, and without them it does nothing. Removing, replacing, or re-labelling
  the UCUM file later would not in itself reverse or invalidate D4: D4 is the principle that a converted number is computed when it is
  read, never stored, within one dimension, and shown with its source, and not the file. It would only change which concepts have a
  conversion. *(The file and its status are not in the accepted scope: D5. The principle is: D4.)*
- A request can be overtaken by a change between being queued and being run (a model, a prompt, a loaded system, a corrected,
  rejected, reopened, or added fact). It then fails `component_unavailable` without storing anything, and asking again is new work (see
  *What asking again means*). *(Not in the accepted scope: the terminology digest and the messages; the refusal itself is ADR-0013's rule. In it: that asking again
  after a fact was corrected, rejected, or reopened is a new run, for D1 and D2.)*

## Alternatives considered
*These record the history of the whole ADR. An alternative being listed here, or a choice being made over it, is not acceptance of the part of the ADR that is outside the accepted scope.*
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

## Decisions of the project owner (answered 2026-10-21; D1 to D4 accepted, D5 not)
The owner answered these in a message of 2026-10-21 and then decided to accept D1 to D4 only, with the mechanisms and consequences they need. The answers say what is built and documented;
**D5's answer was conditional and is not an accepted decision** (see *Scope of the acceptance*).

| # | Question | What was built | The owner's answer (2026-10-21) |
|---|---|---|---|
| D1 | May a reviewer *correct* a mapping, by choosing another loaded concept? | **No.** A mapping is verified, rejected, or reopened. | **Keep it.** Mappings cannot be changed to another concept; the decisions stay `verify`, `reject`, `reopen`; no `corrected` state and no editing workflow. **The limitation is to be stated plainly** (after a rejection, that wording of that revision cannot be mapped again; a new fact revision is the path), in this ADR and in the Playbook. No schema change, no relaxing of the uniqueness. |
| D2 | What happens to a mapping when the fact is corrected? | It stays, attached to its revision; the new wording is mapped when the version is normalized again. | **Keep it.** A mapping stays with the revision it was made for and is never silently moved. The screens must identify the revision and **distinguish a historical mapping from the fact's current revision** (done: `current_revision_number` and the "Earlier revision" mark). |
| D3 | Should a model ever be asked about a unit? | **No.** Units are matched by rules only. | **Keep it.** No model assigns or converts a unit. Pinned by tests on the domains asked about, the shape of the reply, the prompt, and the recordings. |
| D4 | Is showing a computed converted value acceptable, and is the table the right size? | **Yes**, computed on reading, within one dimension, 36 units, exact. | **Keep it, converting at read time only**, never storing a converted value, with source and target shown. Not valid merely because a code is in the table: each factor is derived again by a test. A rejected unit mapping gets no conversion (a defect found while checking this). |
| D5 | The UCUM licence (and any real subset the owner loads) | The file ships codes and names written for MedAtlas by an AI agent, with no definitions or descriptions (see *Provenance* for what was compared). | **Answered conditionally; not accepted as a decision of this ADR.** Copyright notice and licence link added; the version label corrected to the table actually read (2.2); provenance stated; **the licence interpretation remains unresolved**; the repository stays an internal project's, and public redistribution is **not** approved. No legal approval is claimed. |

**Still open after these answers and the acceptance:** see *Scope of the acceptance*, which lists what is pending.

## Scope of the acceptance (2026-10-21)
On 2026-10-21 the project owner decided to accept **D1 to D4, including only the mechanisms and consequences necessary to implement them**,
and to keep **D5 and its unresolved UCUM questions separate**. Everything else in this ADR stays `Proposed`: it is described here, and it is
built and tested, but being built is not acceptance. (An earlier version of this section read the decision more widely, as "everything in the
*Decision* except D5". The owner narrowed it the same day; see *Revisions made while Proposed*.)

**What "necessary" means here.** A mechanism or consequence is in scope only if D1, D2, D3, or D4 could not work, or would not be true as
stated, without it. A mechanism being useful, safer, or already implemented is not enough. That is a reading, and the borderline cases are
listed below so that none is accepted by accident. What is built and kept but fails the test is listed apart from what is accepted, so that
the two can be told apart.

**Accepted (2026-10-21):**

| Decision | What is accepted | The mechanisms and consequences it needs |
|---|---|---|
| **D1** | A mapping is verified, rejected, or reopened, and not corrected: no `corrected` state, no way to choose another concept. "Verified" means a reviewer confirmed that the concept fits the wording, never that the statement is true | `verification_decision` has a second target, a mapping, numbered per target, with exactly one target per decision; the database refuses a `correct` decision on a mapping, any change to a mapping other than its state, a mapping that is `verified` or `rejected` without a decision that says so, and a decision that starts from the wrong state or skips a number; `concept_mapping` is unique per `(fact, revision, field)`, and a rejected mapping still counts. **Consequence, the limitation:** once a mapping is rejected, that wording of that revision is not mapped again; a new revision of the fact is the only path; the reject form says so |
| **D2** | A mapping stays attached to the revision of the fact it was made for, and is never moved or remade; the screens tell an earlier revision from the current one | `concept_mapping` carries the revision; the API returns `revision_number` and `current_revision_number`; the "Earlier revision" mark in the lists, the queue, and the detail. **Consequence:** a corrected fact shows its old mapping against its old words until it is normalized again, and then both are listed |
| **D3** | A model is never asked about a unit and never converts one; units are matched by rules only | A unit wording is matched by the rules (an exact or a synonym match) and by nothing else; the kinds a model is asked about exclude `unit`; its reply has no place for a unit or a number; the prompt says nothing about units; the recordings never show a unit concept (pinned by `test_model_scope.py`). **One check of a reply**, because without it a concept the model was not shown could still become a mapping: a system and code pair that is not a concept in the list the model was shown is discarded and never stored (`concept_not_found`) |
| **D4** | A converted number is computed when it is read, never stored, within one dimension, from the exact table of 36 units, with the stated number and unit and the result shown together; a rejected unit mapping has none | `quantity` on the mapping response with `source_value` and `source_unit`; each factor derived again by a test; mass is not converted to amount concentration; a result that cannot be written exactly is not shown; the text says the number is only as reliable as the unit match. It applies to concepts of the system `ucum` *when that system is loaded* |
| **Asking again** (*What asking again means*), as far as D1 and D2 need it | D2: a corrected fact's new wording is mapped by asking again, so asking again must be new work; D1: a new revision of the fact is the only way out of its limitation | The `normalize` stage in `processing_run`; a component version that carries the wordings digest (which facts of the version, not rejected, at which revision), so that asking again after a fact was corrected, rejected, or reopened queues a new run |

**Built and kept, but not accepted** (implemented, tested, and described in this ADR; D1 to D4 would work and be true as written without
them, so by the criterion above they are not part of the acceptance; the owner can accept any of them later by an amendment, and nothing
here asks for them to be removed or weakened):
- **Reply validation other than the one check above**: the checks `unknown_item`, `duplicate_item`, and `incomplete_concept` (the first
  check a match fails is its reason), that each match of a reply is judged on its own, that a run is all or nothing (it fails and stores
  nothing if any batch gets no usable reply), that discarded matches are counted and recorded by position and reason code, and the limit
  that fails a run (`limit_exceeded`) rather than show part of the list. (That AI output is validated against the domain before it is
  kept, and that a code outside the loaded terminology is discarded and counted, is required without this ADR: AGENTS.md section 8,
  ADR-0003, ADR-0014, AI-ARCHITECTURE sections 6 and 7, and the M7 entry of the roadmap. Leaving this ADR's particular checks out of the
  acceptance does not suspend that requirement; it only leaves their list and their reason codes Proposed.)
- **Matching beyond units**: rules first for conditions, observations, and substances, and "more than one candidate maps nothing". (That
  deterministic matching comes before a model is already in AI-ARCHITECTURE section 7 and the M7 entry of the roadmap; what this ADR adds,
  and has not had accepted, is the exact comparison and the rule for more than one candidate.)
- **The terminology digest, the checks built on it, and the wording of the refusal messages**: the terminology digest in a run's component
  version, the refusal of a run because loaded terminology changed after it was queued, and the messages. (That a run never executes
  under a label that is no longer true, and fails `component_unavailable` instead, is the rule of ADR-0013 and of its M5a amendment for
  every stage, and is accepted there. For `normalize` that rule applies to whatever the component version contains: with the wordings
  digest in the accepted identity, a run whose wordings changed after it was queued is refused by ADR-0013's rule, not by a decision of
  this ADR.)
- **Privacy protections of the model call**: the model is shown the concepts it may choose from and the wordings of facts, never the
  note; wordings and reasons are never logged; responses that carry them are `private, no-store`. They stay in force: ADR-0016, the
  security baseline in ARCHITECTURE, PROJECT section 8 (item 9: sensitive medical content is not written to logs or telemetry), and
  AGENTS.md sections 7 and 10 require them whether or not this ADR does, and being outside the acceptance does not permit handling data
  less carefully.
- **Schema constraints beyond those named above**: that the fact is of the field's kind, that a concept's domain is the field's domain,
  and that the run is a `normalize` run of the version the fact comes from.
- **Migration 0016 as a whole**, as a change that adds to the database without touching existing rows.

**Not accepted, and still Proposed:**
- **D5**: everything that decides whether and how the UCUM subset file `ucum-2.2-s1.json` may be kept, shown, or shared: its licence reading,
  its provenance, the 52 codes and their names, its internal-only posture, and its `license_note`. The paragraphs *Licence and safety* and
  *Provenance of the 52 codes* and the D5 row of the owner's table are **evidence and a conditional answer, not accepted decisions**.
- **Terminology content**: which files ship (the sample file `medatlas-sample-1.json` and the UCUM file), the rule that no licensed vocabulary
  (SNOMED CT, LOINC, RxNorm, ICD) is in the repository and none is written from memory, and the loader (the file format, the content hash,
  the immutability of loaded terminology, the term-uniqueness rules, and "only the latest version of each system is used"). This is the
  owner's own answer of 2026-10-20 and the implemented state; it is neither D1 to D4 nor D5.
- **The reference tables beyond what a mapping needs**: `terminology_system`, `concept`, and `concept_term` are accepted only as what a mapping
  points at and the rules match against.
- **The order of the review queue**, the **golden mapping evaluation**, the **numbers** 300 and 40 and the **normalized forms** the rules
  compare (values and implementation, not decisions), and the choice of one prompt.

**Borderline readings, stated so that none is accepted by accident.**
1. *Terminology content and the rule on licensed vocabularies* are excluded, although the code depends on them. They can be accepted by an
   amendment if the owner wants.
2. *Validation around the model call* is accepted only as far as D3 needs it: units are not shown to a model and have no place in its
   reply, and a pair that is not in the list shown is discarded. If the owner reads D3 as not needing even that check (because the list
   shown to a model holds no unit, so a unit could not be proposed from it), the check moves to the built-and-kept list; if the owner
   reads D3 as needing the other checks of a reply as well, that is an amendment. Either way, domain validation of what a model returns
   stays required by AGENTS.md section 8 and ADR-0003, so the check cannot be removed on the strength of this reading.
3. *The reference tables* are accepted only as the target of a mapping and the thing rules match against.
4. *If D5 is answered by removing or replacing the UCUM file*, D4's conversion has no UCUM concepts to convert and does nothing until
   concepts with a conversion are loaded. That does not reject, reverse, or amend D4, which is a principle about how a converted number is
   computed and shown and not about a file; no other accepted meaning changes either.
5. *The wordings digest is accepted and the terminology digest is not*: D1 and D2 need asking again to be new work after a fact changes,
   and they do not need it to be new work after more terminology is loaded. A terminology digest is built, kept, and useful, and is
   outside the acceptance, with the refusal of a run because terminology changed. The refusal itself is not this ADR's to accept or
   not: ADR-0013 (accepted) already requires every stage to refuse a run whose recorded identity no longer holds. What this ADR decides
   is what the identity of a `normalize` run contains, and only the wordings digest of that is accepted. **This is a reading for the
   owner to confirm**: if the owner wants the terminology digest in the identity too, that is an amendment.
6. *The privacy protections* are outside the acceptance because D1 to D4 do not need them, and they remain required by the documents named
   above. This is the narrowest reading of the criterion, not a judgement that they are unimportant.
7. *The coupling in the code.* Reply validation is one function (`MatchValidator.check`) that applies its checks to each match in a fixed
   order and gives the first failure as the reason; the accepted check (`concept_not_found`) is the last of them, and a match that fails
   an earlier check never reaches it. The accepted check cannot be switched on or off apart from the others, and the counts and recorded
   reason codes mix accepted and unaccepted reasons. That can be described accurately, so nothing is changed. If the owner wants the
   accepted check isolated in the code, the smallest change would be to give the lookup of the pair in the list its own method, so that
   a test can pin it alone; it changes no behavior and is not proposed here.

**Pending. None of this has been done, and nothing here implies it:**
- **D5 licensing and terminology review:** pending.
- **Human review of all 52 concepts:** pending. No person has reviewed the codes or their names.
- **Native Thai review:** pending. No native speaker has reviewed the 163 strings M7 added; three were edited by an agent after M7 closed.
- **Real-model behaviour validation:** pending. Only recorded replies have been evaluated; no live evaluation has been run.
- **Licensor response and qualified legal review:** pending. No one has been contacted; no legal review has taken place.

**What this acceptance does not mean.** It is not approval of D5; not approval of public redistribution of UCUM content, or of this
repository or the UCUM file beyond the project; not a human review of the 52 concepts; not a native Thai review; not validation of any
model's behaviour; not a response from the Licensor; and not a legal clearance. The repository stays an internal project's.

**Changes from here.** Later changes are recorded in a dated *Amendments* section (ADR README). Answering D5, or accepting the excluded
parts, or any of the mechanisms that are built and kept but not accepted, would be such an amendment, or an ADR of its own. The section
*Revisions made while Proposed* is the history of the text before this acceptance was committed, and is not extended after that.

## Revisions made while Proposed
An accepted ADR records later changes in a dated *Amendments* section (ADR README). This one was not accepted until 2026-10-21, so its text
was edited in place until then, and the edits since the owner's answers of 2026-10-21 are listed here so that they can be seen. **Every
entry below was made while the text was `Proposed`; none of them records a decision that had been accepted when it was made.** What is
accepted now is stated only in *Scope of the acceptance*.
- **2026-10-21, while applying D1.** *Found while applying the owner's answers:* the first version of the run identity covered the
  terminology only. Then a fact corrected after it was normalized could not be mapped with the same model: "Match again" returned the run
  that existed and did nothing, so the "new fact revision" that D1 names as the way to a new mapping was a way in name only. The wordings
  digest was added (*What asking again means*); a test pins both halves (nothing changed: the same run; a correction: a new one). This was
  a change to a decision in the text as first written, not only to the code.
- **2026-10-21, post-M7 review.** Evidence recorded again from first-hand reading of the licence and the table (*Licence and safety*,
  *Provenance*): "all 52 [codes] were found in the table" corrected to 13 entries and 39 built from entries; "no text of the specification
  is copied" and "the names are ours" corrected to what was compared; the half-quotation of section 10.3 completed; the announced licence
  review and the differing copyright notices recorded.
- **2026-10-21, post-M7 audit.** The claim that no passage of the specification is copied was narrowed again to what was actually
  compared (the table's names and properties, not the specification's text); that no person has reviewed the codes was stated; the
  refusal rules (`component_unavailable`) were described by their actual conditions; this section and *Scope of an acceptance* (later
  *Scope of the acceptance*) were added. The `component_unavailable` message on the matching panel was corrected to match (English and Thai; the Thai is not natively reviewed).
- **2026-10-21, the owner's decision.** D1 to D4 accepted, D5 kept separate. The status line, the heading and introduction of the owner's
  decisions, the wording of the D5 row ("answered conditionally; not accepted"), and the section *Scope of the acceptance* (formerly
  *Scope of an acceptance*, written for the decision) were changed to say so. No decision in the text changed.
- **2026-10-21, the owner narrowed the scope.** The first record of the decision read it as "everything in the *Decision* except D5". The
  owner's decision is narrower: D1 to D4, including only the mechanisms and consequences necessary to implement them. The status line,
  *Scope of the acceptance*, the note under each heading of the *Decision*, and the tags in *Consequences* were rewritten to say so. The terminology
  content, the loader, the rest of the reference tables, the order of the review queue, and the golden evaluation moved from "accepted" to "not
  accepted, still Proposed". No decision in the text changed.
- **2026-10-21, the criterion applied again, before the acceptance was committed.** The owner's criterion (a mechanism is accepted only if,
  without it, D1 to D4 would not work or would not be true as written) was applied to what the previous entry still counted as accepted.
  The privacy protections of the model call, the refusal rules (`component_unavailable`), the terminology digest, the reply checks other
  than "a pair that is not in the list shown is discarded", rules first beyond units, and the schema constraints beyond those D1 and D2
  name moved from "accepted" to a list of what is built and kept but not accepted. The notes under the headings, the tags in *Consequences*,
  and the status line were rewritten to match. The owner's decision did not change and no decision in the text changed; the record of the
  decision was brought closer to it. No application code, schema, or migration was changed for this, and no safeguard of the model call
  was weakened.
- **2026-10-21, where what was kept comes from (a further check, before the acceptance was committed).** Several of the things listed as
  built and kept but not accepted rest on rules that hold without this ADR: that a run whose recorded identity no longer holds fails
  `component_unavailable` is ADR-0013's rule (accepted, with its M5a amendment); that a model's output is validated against the domain and
  a code outside the loaded terminology is discarded and counted is AGENTS.md section 8, ADR-0003, and AI-ARCHITECTURE section 7; that
  deterministic matching comes before a model is AI-ARCHITECTURE section 7 and the M7 roadmap entry; that sensitive content is not logged
  is PROJECT section 8. The lists now say so. What is this ADR's alone and not accepted is narrower than the "refusal rules" named in the
  entries above: the terminology digest, the refusal of a run because terminology changed, and the wording of the messages. No decision in
  the text changed and no scope was added.

## What would justify revisiting
Authentication and roles (M19), which change who may verify; a milestone that needs a corrected mapping or concept hierarchies (M14);
embedding retrieval (M12), which would lift the limit on the list shown to a model; the evaluation design of M17, which may want
reviewer labels on mappings; a decision to load a licensed vocabulary.
