# Terminology files

**One file here is ours; the other lists codes that belong to someone else.** `medatlas-sample-1.json` is synthetic and ours.
`ucum-2.2-s1.json` lists unit codes of the Unified Code for Units of Measure, which is **copyrighted and licensed** (see below), with display
names and spellings written for MedAtlas by an AI agent (see below for what was and was not compared). No licensed *vocabulary* (SNOMED CT, LOINC, RxNorm, ICD) is here. These files are the coding systems
that `make terminology` (`python -m medatlas terminology load`) loads, so the words of facts can be matched to concepts
([`docs/TERMINOLOGY.md`](../../../docs/TERMINOLOGY.md), [ADR-0020](../../../docs/adr/0020-terminology-and-normalization.md)).

| File | System | Kind | What it is |
|---|---|---|---|
| `medatlas-sample-1.json` | `medatlas-sample` v1 | `local_sample` | 47 concepts (conditions, measurements, medicines) with **codes invented for MedAtlas** (`COND-`, `OBS-`, `SUBST-` and a slug) and the synonyms a careful reader would accept. It stands for **no standard**: a match to it says what this file says, never that a standard code applies. |
| `ucum-2.2-s1.json` | `ucum` v2.2-s1 | `external_subset` | 52 common units by their UCUM codes (UCUM 2.2, our subset 1), with display names and spellings written for MedAtlas. The file has no definitions or descriptions; its names were compared only with the names and properties of UCUM's table, not with the text of the specification, and some are plain unit names that the table also uses. See *UCUM* below. |

## UCUM: copyright, licence, provenance (ADR-0020, D5)

- **Copyright.** The Unified Code for Units of Measure (UCUM) is © 1999-2024 Regenstrief Institute, Inc. All rights reserved. Its terms are
  the *UCUM Copyright Notice and License* (labelled "Version 1.1, June 2024"): https://ucum.org/license . The same notice is in the
  file's `license_note`, which the Terminology page shows. The specification page states a different notice ("© 1998-2024, Regenstrief
  Institute, Inc. and the UCUM Organization"); which one a user of the codes should show is not settled.
- **Not settled.** The licence is a worldwide, no-charge, **revocable** grant with conditions (no adding, deleting, or modifying the Work's
  content; no Derivative Works; a copyright notice and the licence link when the Work is reproduced or distributed in its entirety). It
  does not say whether a file that lists some unit codes with names of its own is within the grant. The official repository's README
  announces a review of the licence; its survey page returned 404 and the outcome is not known. **No legal review has taken place, and
  nothing here approves sharing this repository, or this file, beyond the project.** This is not legal advice.
- **Provenance.** The 52 codes were **written by an AI agent from general knowledge, not copied from the distribution.** They were then
  checked against the official `ucum-essence.xml` (`version="2.2"`, `revision-date="2024-06-17"`), first through a subagent and again,
  directly, on 2026-10-21 by a throwaway script (not in the repository): 13 of the 52 codes are entries of the table, and the other 39
  are built from its entries (with a prefix or a quotient; one also has a braced annotation). Saying "all 52 were found" in the table,
  as an earlier version of this file did, was not accurate for those 39. That is a check that the parts exist; it is **not** a check
  against UCUM's full grammar and **not a person's review: no person has reviewed the 52 codes or their names.** The display names and
  spellings were compared on the same day with the `name` and `property` texts of the table (not with the text of the specification): 13
  of the 52 concepts have one that equals a name in it (plain unit names such as `gram`, `liter`, `percent`) and none equals a property.
  The file's format has no field for a definition or a description. What this does not show is whether anything matches the
  specification's own prose, which was not compared. The label was `2.1-s1` until the first check. Evidence and the questions to put to a licensing adviser:
  [`docs/reviews/M7-ucum-licence.md`](../../../docs/reviews/M7-ucum-licence.md).
- **Do not add more UCUM material** (definitions, descriptions, tables) to this directory without the licence question settled by the
  owner.

**Do not add a licensed vocabulary here** (SNOMED CT, LOINC, RxNorm, ICD), and never write a code from memory: a wrong code that looks real
is worse than a plainly local one. (The UCUM file's codes were written that way and checked afterwards, as said above; that is the
exception to explain, not the pattern to repeat.) A person who is entitled to a subset can load it from a file kept outside the repository with
`python -m medatlas terminology load --file PATH`.

A file is one version of one system and is **immutable once loaded**: changing a concept means raising `version`, because loading changed
content under the same code and version is refused. A file that contradicts itself (two concepts with one code, or two concepts of one
kind sharing a term) is refused before anything is stored. Format and rules: [`docs/TERMINOLOGY.md`](../../../docs/TERMINOLOGY.md).
