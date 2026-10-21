# M7 review: the UCUM licence, the version, and the provenance of the 52 codes

**Written 2026-10-21, after M7 closed, for the project owner.** It is evidence and a list of questions. **It is not legal advice, it
approves nothing, and no one outside the project has been contacted.** The repository stays an internal project's repository; nothing
here approves sharing it, or `backend/fixtures/terminology/ucum-2.2-s1.json`, beyond the project. ADR-0020 is accepted for D1 to D4 only; D5 (this question) is not accepted and stays `Proposed`.

The earlier account of the licence (ADR-0020, *Licence and safety*) came through a subagent. **This review read the sources
directly**, so what follows says for each source whether it was read first hand.

## 1. What was read, and what it showed

| Source | Read | Result |
|---|---|---|
| https://ucum.org/license | Directly, 2026-10-21 (HTTP 200, 31,763 bytes, converted to text) | *UCUM Copyright Notice and License*, "Version 1.1, June 2024"; the preamble still says "Unified Code for Units of Measure (UCUM) Version 1.0 License"; "copyright ©1999-2024, Regenstrief Institute, Inc. All rights reserved"; 12 sections and an appendix |
| `LICENSE.md` of https://github.com/ucum-org/ucum at tag `v2.2`, and on `main` | Directly, through `gh api` (14,158 bytes; the two are byte-identical) | Same title, version and text as the page. Compared by sentence: 71 of 75 sentences are identical after normalising quotes and markup; the other 4 differ only in markup. GitHub's own licence detection reports `NOASSERTION` (it could not classify the text) |
| https://unitsofmeasure.org/license (the URL the licence's appendix gives) | Fetched (HTTP 200, 31,809 bytes); **not compared line by line** | Resolves; its text was not checked against the page |
| https://ucum.org/ucum (the specification page) | Directly, header only | "Version: 2.2", "Revision: N/A", "Date: 2024-06-17"; "Copyright © 1998-2024, Regenstrief Institute, Inc. and the UCUM Organization" |
| `ucum-essence.xml` at tag `v2.2`, and on `main` | Directly, through `gh api` (82,776 bytes; SHA-256 `dfccea1b5dc284245ebae97edd1dc03c45864da4e87df55bc9851797b4fd0b61`; the two are byte-identical) | Root element `version="2.2" revision="N/A" revision-date="2024-06-17"`; 24 prefixes, 7 base units, 305 units (counted by pattern) |
| Releases of the repository | Directly, through `gh api` | Tag `v2.2`, published 2024-06-28; older tags `RELEASE_2.0`, `RELEASE_1_FINAL`; no newer release. The default branch was last pushed on 2025-07-09 |
| https://ucum.org/survey | Directly | **HTTP 404**, as on the first reading |
| `README.md` of the repository (tag `v2.2` and `main`) | Directly | Under "Help inform potential changes to the UCUM license": "We would like to understand your use of UCUM, specifically any adverse limitations imposed by the current license. Our goal is a license that permits legitimate use of UCUM while maintaining its free nature and ensuring its longevity as an international standard", with a link to `https://ucum.org/survey` |

**Version.** The fixture's label `2.2-s1` (UCUM 2.2, our subset 1) matches the official table (`version="2.2"`, `revision-date="2024-06-17"`)
and the specification page. The licence has its own number ("1.1, June 2024"), which is not the UCUM version.

**What the downloads were for.** They were read in a scratch directory outside the repository and used to check the claims below. Nothing
from them was added to the repository. The scratch copies of the licence page, the specification page, and the table were deleted
afterwards.

## 2. What the licence says (reading it, not interpreting it)

Section numbers are the licence's own.

- **§1.9, the Work:** "the Unified Code For Units Of Measure ('UCUM'), including the UCUM Specification, in any form, made available under
  the License, as indicated by a copyright notice that is included in or attached to the work". It does not mention unit codes, subsets,
  or data files.
- **§2, the grant:** "a worldwide, non-exclusive, no-charge, royalty-free, **revocable** license to reproduce, publicly display, publicly
  perform, and distribute the Work, and to use the Work for the purposes of developing and commercializing Software Applications that will
  communicate with and interoperate with the Work".
- **§3, conditions.** You may not: develop or promulgate a different standard for units; dilute the Work's purpose; use it "in any way that
  expressly or implicitly change its meaning"; "add, delete, or modify the Work's content including field names, field contents,
  descriptions, and comments"; or "use the Work to create Derivative Works". **Attribution:** "If you reproduce or distribute copies of
  the Work in its entirety", provide a copyright notice, a notice that refers to the licence, a notice that refers to the disclaimer of
  warranties, and the licence's text or URL.
- **§1.3, Derivative Works:** work "based on (or derived from) the Work" whose modifications "represent, as a whole, an original work of
  authorship"; "a Software Application that merely communicates with and/or interoperates with an unmodified instance of the Work is not a
  Derivative Work".
- **§10:** §10.1 rights end if the licensee fails to comply; §10.2 they come back if the violation is cured within 30 days of its
  discovery or on reinstatement; §10.3 "the Licensor may also offer the Work under separate terms or conditions or stop distributing the
  Work at any time; however, doing so will not terminate this License". **The text does not say when or how a grant is revoked other than
  by §10.1**, although §2 calls it "revocable".
- **§12.1:** "this License does not, and shall not be interpreted to, reduce, limit, restrict, or impose conditions on any use of the Work
  that could lawfully be made without permission under this License".
- **§6:** no permission to use the Licensor's names or marks "except as required for reasonable and customary use in describing the origin
  of the Work".

**Observations that matter for the question (not conclusions):**

1. The licence is written about the Work as a whole. Whether a list of 52 code strings, with display names and synonyms we wrote, is
   a "copy of the Work", part of the Work's "content", a Derivative Work, or none of these, **is not answered by the text.**
2. A deletion (§3: "delete ... the Work's content") could be read onto any subset of a copy. Whether a list of identifiers is a copy
   of the Work's content at all is the same open question.
3. §12.1 points to law outside the licence: whether short identifiers, names of units, and facts about units can be protected at all
   depends on copyright law, which varies by country. That is for a qualified adviser.
4. The attribution duty in the text applies to reproducing or distributing the Work "in its entirety". The note in the fixture gives the
   notice, the licence version, and the URL, but **not** a notice referring to the disclaimer of warranties (§7). Under the text that is
   only required if the Work is distributed in its entirety, which this file is not claimed to be.
5. The official notices are **not consistent about the holder and the years**: the licence says "©1999-2024, Regenstrief Institute, Inc."; the
   specification says "© 1998-2024, Regenstrief Institute, Inc. and the UCUM Organization"; the site footer says "© 1999-2026
   Regenstrief Institute, Inc." The fixture's note uses the licence's. Which one a user of the codes should show is a question for the
   Licensor.
6. Whether the grant's stated purpose ("developing and commercializing Software Applications that will communicate with and interoperate
   with the Work") covers an internal research project, or a public repository, is not stated.
7. A licence review is announced (the repository's README), the survey that feeds it is unreachable, and the outcome and dates are not
   known. Copies obtained under version 1.1 may or may not stay under it; the text does not say.

## 3. What is known about the 52 codes

| Question | Answer, with the evidence |
|---|---|
| Who wrote them, and from what? | An AI agent, from general knowledge, during M7. They were **not** copied from the distribution by a person with the right to use it (ADR-0020, *Provenance*) |
| Were they checked against the official table? | Yes, twice. Through a subagent on 2026-10-21 (reported "all 52 found"), and **directly in this review** by a throwaway script (not in the repository) that took the prefixes, base units, and units of the `v2.2` table and resolved every code into them |
| Result of the direct check | All 52 resolve. **13 are entries of the table** (`%`, `Cel`, `[degF]`, `g`, `[lb_av]`, `m`, `[in_i]`, `[ft_i]`, `L`, `s`, `min`, `h`, `d`). **39 are not entries**: they are built from entries with a prefix or a quotient (for example `mg/dL`), and one of them, `mL/min/{1.73_m2}`, also carries a braced annotation. So "all 52 were found in the table", as the first account and the first documentation said, was **not accurate** for 39 of them; the documentation was corrected in this review |
| What the check does not show | That each code is valid in UCUM's **full grammar** (precedence, annotations, exponents), that the codes mean what the display names say, or that anyone reviewed them. **No person has reviewed the 52 codes** |
| Were the display names and spellings copied from the specification? | **That was not compared, so it is not known.** They were written by an AI agent from general knowledge, and the file's format has no field for a definition or a description. They were compared with the `name` and `property` texts of the table, **not** with the specification's prose (this review read that page's header only): **13 concepts have a display name or spelling equal to a name in the table** (plain unit names: `gram`, `liter`, `percent`, `day`, ...; the same 13 concepts that are table entries) and none equals a property. So the earlier statements "no text of the specification is copied" and "the names are ours" were stronger than the evidence, and a first correction to "no definition, description, or passage is copied" still claimed more than was compared; the documents and the file's `license_note` now say only what was compared |
| Are the conversion factors the project's own? | The 36 factors of `backend/src/medatlas/terminology/service/unit_conversion.py` are checked by `test_unit_conversion.py`, which derives each again from SI prefixes, the litre as a cubic decimetre, and the international inch, foot, and avoirdupois pound. That test does not read UCUM's definitions. It is arithmetic on prefixes, not a check against UCUM |

The table below is the whole of it, for a person who reviews the codes against the distribution. "Resolves into" is what the script found;
"Text equal to a table name" is a display name or spelling that equals a `name` in the table.

| # | Code | Display name | Resolves into | Text equal to a table name | Conversion in MedAtlas |
|---|---|---|---|---|---|
| 1 | `g/L` | gram per litre | entry `g` / entry `L` | — | to `g/L` |
| 2 | `mg/L` | milligram per litre | prefix `m` + entry `g` / entry `L` | — | to `g/L` |
| 3 | `ug/L` | microgram per litre | prefix `u` + entry `g` / entry `L` | — | to `g/L` |
| 4 | `g/dL` | gram per decilitre | entry `g` / prefix `d` + entry `L` | — | to `g/L` |
| 5 | `mg/dL` | milligram per decilitre | prefix `m` + entry `g` / prefix `d` + entry `L` | — | to `g/L` |
| 6 | `ug/dL` | microgram per decilitre | prefix `u` + entry `g` / prefix `d` + entry `L` | — | to `g/L` |
| 7 | `ng/dL` | nanogram per decilitre | prefix `n` + entry `g` / prefix `d` + entry `L` | — | to `g/L` |
| 8 | `mg/mL` | milligram per millilitre | prefix `m` + entry `g` / prefix `m` + entry `L` | — | to `g/L` |
| 9 | `ug/mL` | microgram per millilitre | prefix `u` + entry `g` / prefix `m` + entry `L` | — | to `g/L` |
| 10 | `ng/mL` | nanogram per millilitre | prefix `n` + entry `g` / prefix `m` + entry `L` | — | to `g/L` |
| 11 | `pg/mL` | picogram per millilitre | prefix `p` + entry `g` / prefix `m` + entry `L` | — | to `g/L` |
| 12 | `mol/L` | mole per litre | entry `mol` / entry `L` | — | to `mol/L` |
| 13 | `mmol/L` | millimole per litre | prefix `m` + entry `mol` / entry `L` | — | to `mol/L` |
| 14 | `umol/L` | micromole per litre | prefix `u` + entry `mol` / entry `L` | — | to `mol/L` |
| 15 | `nmol/L` | nanomole per litre | prefix `n` + entry `mol` / entry `L` | — | to `mol/L` |
| 16 | `pmol/L` | picomole per litre | prefix `p` + entry `mol` / entry `L` | — | to `mol/L` |
| 17 | `mmol/mol` | millimole per mole | prefix `m` + entry `mol` / entry `mol` | — | not converted |
| 18 | `mm[Hg]` | millimetre of mercury | prefix `m` + entry `m[Hg]` | — | not converted |
| 19 | `kPa` | kilopascal | prefix `k` + entry `Pa` | — | not converted |
| 20 | `%` | percent | table entry | percent | not converted |
| 21 | `Cel` | degree Celsius | table entry | degree Celsius | not converted |
| 22 | `[degF]` | degree Fahrenheit | table entry | degree Fahrenheit | not converted |
| 23 | `/min` | per minute | 1 / entry `min` | — | not converted |
| 24 | `kg` | kilogram | prefix `k` + entry `g` | — | to `g` |
| 25 | `g` | gram | table entry | gram | to `g` |
| 26 | `mg` | milligram | prefix `m` + entry `g` | — | to `g` |
| 27 | `ug` | microgram | prefix `u` + entry `g` | — | to `g` |
| 28 | `[lb_av]` | pound (avoirdupois) | table entry | pound | to `g` |
| 29 | `m` | metre | table entry | meter | to `m` |
| 30 | `cm` | centimetre | prefix `c` + entry `m` | — | to `m` |
| 31 | `mm` | millimetre | prefix `m` + entry `m` | — | to `m` |
| 32 | `[in_i]` | inch (international) | table entry | inch | to `m` |
| 33 | `[ft_i]` | foot (international) | table entry | foot | to `m` |
| 34 | `L` | litre | table entry | liter | to `L` |
| 35 | `dL` | decilitre | prefix `d` + entry `L` | — | to `L` |
| 36 | `mL` | millilitre | prefix `m` + entry `L` | — | to `L` |
| 37 | `uL` | microlitre | prefix `u` + entry `L` | — | to `L` |
| 38 | `10*9/L` | billion per litre | entry `10*` ^9 / entry `L` | — | to `10*9/L` |
| 39 | `10*3/uL` | thousand per microlitre | entry `10*` ^3 / prefix `u` + entry `L` | — | to `10*9/L` |
| 40 | `10*6/uL` | million per microlitre | entry `10*` ^6 / prefix `u` + entry `L` | — | to `10*9/L` |
| 41 | `10*12/L` | trillion per litre | entry `10*` ^12 / entry `L` | — | to `10*9/L` |
| 42 | `/uL` | per microlitre | 1 / prefix `u` + entry `L` | — | to `10*9/L` |
| 43 | `/mm3` | per cubic millimetre | 1 / prefix `m` + entry `m` ^3 | — | to `10*9/L` |
| 44 | `U/L` | unit per litre | entry `U` / entry `L` | — | not converted |
| 45 | `[IU]/L` | international unit per litre | entry `[IU]` / entry `L` | — | not converted |
| 46 | `meq/L` | milliequivalent per litre | prefix `m` + entry `eq` / entry `L` | — | not converted |
| 47 | `mosm/kg` | milliosmole per kilogram | prefix `m` + entry `osm` / prefix `k` + entry `g` | — | not converted |
| 48 | `mL/min/{1.73_m2}` | millilitre per minute per 1.73 square metres | prefix `m` + entry `L` / entry `min` / annotation `{1.73_m2}` | — | not converted |
| 49 | `s` | second | table entry | second | not converted |
| 50 | `min` | minute | table entry | minute | not converted |
| 51 | `h` | hour | table entry | hour | not converted |
| 52 | `d` | day | table entry | day | not converted |

## 4. What stands in the way of approving public redistribution

Public redistribution of the repository, or of the UCUM file, is **not approved**, and this review gives no basis for approving it. Exactly:

1. **The licence does not say** whether a data file that lists some UCUM codes, with names the project wrote, is within the grant, a
   Derivative Work, or an act of adding or deleting content (§2, §3, §1.3).
2. **No legal review** has taken place, and this review is not one.
3. **The grant is called revocable**, a review of the licence is announced, its survey page is unreachable, and its outcome is unknown.
4. **No person has reviewed the 52 codes**, and 39 of them are not entries of the table but expressions built from it.
5. **The copyright holder and years are stated differently** in the licence and the specification.
6. 13 display names equal the table's names (plain unit names), and the names were not compared with the specification's prose. Whether either
   matters is for an adviser to say; this review does not say that it is harmless.

## 5. Questions that could be put to the Licensor or a qualified adviser

**Nothing has been sent.** Whether to ask, whom, and what to disclose about the project is the owner's decision. The questions disclose
nothing about MedAtlas beyond "a software project that lists some UCUM unit codes in a data file".

1. A data file in a software repository lists a **subset** of UCUM unit codes (the case-sensitive form), each with a display name and
   synonyms written by the project, and no definitions or descriptions. Is that file within "the Work", a "Derivative Work" (§1.3), or an act
   of "add, delete, or modify the Work's content" (§3)?
2. If only the **code strings** are listed, is that within the grant of §2? Is the attribution duty of §3 (copyright notice, licence
   reference, disclaimer reference, URL) triggered by a partial list, or only by reproducing the Work "in its entirety"? What notice do
   you ask for in each case?
3. May such a file be **redistributed publicly** (for example in an open-source repository), and does the answer differ for an internal
   research project, a non-commercial one, and a commercial one? Is the stated purpose of §2 ("Software Applications that will
   communicate with and interoperate with the Work") the only one?
4. §2 calls the grant **revocable**; §10 lists termination for non-compliance and says stopping distribution or offering other terms
   "will not terminate this License". In what circumstances, and with what notice, can the Licensor revoke a grant already exercised?
5. What is the **status of the licence review** announced in the repository's README (the survey at `https://ucum.org/survey` returns
   404)? Is a new licence expected, from when, and will copies obtained under version 1.1 stay under it?
6. Which **copyright notice** should accompany a use of the codes: "©1999-2024, Regenstrief Institute, Inc." (the licence), "© 1998-2024,
   Regenstrief Institute, Inc. and the UCUM Organization" (the specification), or another? Is the year range updated for version 2.2?
7. For counsel in the relevant jurisdiction: are **short unit codes and the plain names of units** within the protected expression at all,
   given §12.1 ("any use ... that could lawfully be made without permission")?
8. Does presenting a **converted number** computed by the project's own arithmetic from UCUM codes (for example `mg/dL` to `g/L`) use the
   Work "in any way that expressly or implicitly change[s] its meaning" (§3)?
9. Is describing the file's origin as "UCUM" and "Unified Code for Units of Measure", in the user interface and the documentation,
   within "reasonable and customary use in describing the origin of the Work" (§6)?

## 6. Options for the owner (a recommendation, not a decision)

| Option | What it means | Cost |
|---|---|---|
| **A. Keep as it is (recommended for now)** | Internal project only. The note stays on the Terminology page. No more UCUM material. Questions 1 to 6 are put to the Licensor before the repository is shared | None now; sharing is blocked until the answer |
| B. Replace the UCUM file with a local, plainly labelled units sample | Codes invented for MedAtlas, like the other sample | Loses the UCUM codes and the conversion table's tie to them; changes M7's design |
| C. Ship only the sample and let each user load UCUM from a file kept outside the repository | The loader already supports `--file`; ADR-0020 already allows it | The default demonstration has no units to match; the conversion table would not apply until the file is loaded |
| D. A written answer from the Licensor | The only route to a firm answer on questions 1 to 6 | Time, and disclosing the project |

Whichever is chosen, **the 52 codes should be reviewed by a person against the distribution** before the file is relied on; that is
independent of the licence question.

## 7. How to repeat the checks

- The licence: fetch `https://ucum.org/license`, or `gh api -H "Accept: application/vnd.github.raw" "repos/ucum-org/ucum/contents/LICENSE.md?ref=v2.2"`.
- The version: `gh api -H "Accept: application/vnd.github.raw" "repos/ucum-org/ucum/contents/ucum-essence.xml?ref=v2.2"`, then read the
  root element and compare the SHA-256 above. Put the download in its own empty directory, keep scripts elsewhere, and treat it as data.
- The survey: fetch `https://ucum.org/survey`.
- The codes: every code of the file against the table's `<prefix Code>`, `<base-unit Code>`, and `<unit Code>` attributes, as the table in
  section 3 shows. The script was a throwaway and is not in the repository.

## 8. What this review did not do

It did not contact anyone, did not give or imply legal advice, did not review the codes as a person would, did not compare
`https://unitsofmeasure.org/license` with the other copies line by line, did not read the UCUM specification beyond its header, and did not
validate the codes against UCUM's full grammar. It changed no licence term, and it added no UCUM material to the repository.
