# M12 comparison: evaluation specification (v1, FROZEN 2026-11-03)

**Status: FROZEN on 2026-11-03.** The Owner authorised the freeze in the instruction "Execute M12 S6
AR-3 v4 Through M12 S7" ("Perform the approved query freeze ... Follow the existing M12
specification and decision sheet"). The text below is the third revision of the draft
(`m12-comparison-specification-draft.md`) with this block in place of its header. **Where the text
below says "draft", "proposal", "proposed", "not frozen", or "open", this block governs:**

- Every value that the draft proposed is adopted as written, by that instruction: *K* = 10,000; the
  2.5th and 97.5th percentiles by nearest rank; `DOMAIN` = `medatlas-m12-chance-band-v1` and `SEED` =
  `m12-comparison-1` (section 6); the baseline of section 5; the comparison procedure of section 7;
  the candidate universe of section 3; the 24 queries and their wording, in
  `m12-comparison-queries-v1.json`; the report of the `absent_concept` check; and the other
  proposed resolutions of section 12. Nothing was changed on the way in.
- Decided earlier and unchanged: EV-01 to EV-08 (2026-11-02), S-1 and S-2 and the sixth addendum of
  ADR-0025 (a literal mention is count-only and descriptive, and no metric is derived from it; probe
  T7 is a diagnostic only), Q-8 (strata only from explicit annotations; unavailable in S6).
- T7's output is not recorded in the repository (it is a diagnostic; Q-7).
- The freeze is the set of files in `m12-comparison-freeze-manifest.json` with their SHA-256. A file
  of the manifest is never edited: a change is a new version, made through the Owner.
- **What the freeze does not do.** It does not run the comparison: no code computes the chance
  baseline, a band, or a "beats" cell, so no comparison has been run, no band exists, and nothing may
  be said about whether one method beats another. The evaluation of 2026-11-03 (planning record 6.40)
  asked the three methods the M11 control queries only, and says so. Everything here is synthetic
  (`AGENTS.md`, section 7).

Companion files: `m12-comparison-queries-v1.json`, `m12-comparison-resolution-v1.json`, and
`m12-comparison-freeze-manifest.json`.

## 1. What is compared, and what a result may say

Keyword, semantic, and hybrid retrieval (ADR-0024, ADR-0025) are asked the same queries over the same
passages of the two committed generated datasets, and the results are reported **for each dataset on
its own**: the datasets are different draws of one generator and are never pooled, and no difference
between them is attributed to noise (D13). Semantic and hybrid retrieval use the fake, test-only,
character-pattern embedder `fake-char-pattern@1`, which does not understand words, languages, or
medicine (D2, D11). A result describes the behaviour of these methods on invented English template
text with few queries per class. It says nothing about real semantic quality or clinical utility.

Fixed for the whole report, and printed in its header (a change after the run voids it, D-01):
fusion constant k = 60 (P-10), per-method list depth 100 (P-11), result depth `DEPTH` = 10 (the
harness asks each method for `limit = DEPTH`), cutoffs 1, 5, 10, the model identifier, and the
generator version.

**Run condition, stated in the report's header (the Owner, 2026-11-03).** The evaluation runs against
an isolated evaluation database, and no other session writes to it for the length of the run. The
evaluation operator guarantees this: nothing in the code enforces it, and the write guard checks which
database is named and confirmed, not who else is connected. The coverage check and each search read in
transactions of their own, so the run does **not** use one database snapshot, and the report does not
claim that it does; if a writer had been active the numbers could describe different states of the
database, and the run would be void. Model embedding is made outside every database transaction
(ADR-0014), and no lock or other mechanism is added.

## 2. The queries

- **The control.** The M11 queries (41 and 55), class `exact`. In semantic and hybrid mode they are
  asked in their **words forms only** (the phrase forms are quoted, which those modes refuse); the
  phrase-mode result stays a keyword-only result (D13; pinned by
  `tests/unit/test_control_queries_operator_rule.py`).
- **The comparison set.** `m12-comparison-queries-v0-draft.json`: spelling_variant, morphology,
  misspelling, abbreviation, lay_restatement, and absent_concept (D13). Each query has an id, a class,
  words, and a **target** (a term of the generator's own lists). The draft was written from
  `backend/src/medatlas/synthetic/service/vocabulary.py` only. It is not known to this draft whether a
  target occurs in a dataset: a query whose target has no relevant place in a dataset is **dropped for
  that dataset and listed in the report with its id**, never scored as zero.
- **`absent_concept` queries** (`tuberculosis`, `glaucoma`, `psoriasis`; no target) are a **property
  check**, excluded from recall, MRR, the no-hit count, the baseline, the band, and every status and
  "beats" cell (D13): there is no relevant place for them, so none of those can be computed. For each
  method the report gives, per absent concept, the number of passages returned (out of the depth of 10
  asked for) and the top score. Keyword search is expected to return none, because no word of the
  query occurs; semantic and hybrid search rank every embedded passage by similarity, so they can
  return passages, which is what the check shows and not an error of either. Each concept is verified
  absent by **whole word** in every passage of both datasets before the set is frozen (`edema` occurs
  inside `oedema`; a substring test would be wrong), and the frozen manifest records that verification.
- `lay_restatement` queries are reviewed by the Owner alone, and are few (O-8).

## 3. The universe, and what is relevant

For a dataset *d* let the **candidate universe** *U* be **every passage (`text_chunk`) of the dataset's
evaluation batch, in all of its subjects, with no filter**. It is the same for every method and every
query of the dataset, so the chance baseline does not depend on the method. A method that cannot rank
a passage (keyword returns only passages that match) is still measured against this universe, which
is what makes the three comparable (EV-01). *N* = |*U*|, which `eval retrieval` prints as `passages`.
Semantic and hybrid retrieval rank only embedded passages, so a run is valid only if `coverage` says
every passage of the batch is embedded, and the report prints it.

**Primary relevance (EV-04, ADR-0025 fifth addendum).** For a query *q* with target *t*, the answer key
is the primary relevance label:

- A **place** is a document of the dataset (its `key`) and one segment of it (its path). The **relevant
  places** *R_key(q)* are the places where the key lists a statement of *t*, whatever its kind (the rule
  of `labelled_queries`, unchanged). *P* = |*R_key*|.
- A passage is **relevant** if it lies in a relevant place and overlaps the character range of one of
  the key's quotes there (the rule of `score_query`, unchanged). *M* = the number of relevant passages,
  and *m_p* the number in place *p*.
- A statement of the key counts whatever its polarity or experiencer: a note that says "no edema" has
  a key statement of `edema` with polarity `negated`, and its place is relevant (the key is the label;
  the breakdowns below separate them).

**Literal mentions are counts, and nothing else.** A **literal mention** is the target's words found in
a place by the counting rules of probe T7 (version 1, `backend/scripts/t7_key_vs_mentions.py`). The
words are the **target's own words**, not the query's: the query is the variant being tested. A
literal mention is not primary relevance, not secondary relevance, and not the basis of any metric
(the Owner, 2026-11-03; ADR-0025, sixth addendum). It is used for the descriptive counts of section 9
and for nothing else. Probe T7 is a diagnostic only: its output is not a relevance label and not
evidence that one method is better than another.

*R_key* is resolved from each dataset by the rule above when the set is frozen; it is not written into
the query-set file. Nothing in this draft was resolved, because that reads the datasets.

**Polarity and experiencer (kept from O-3, only from explicit annotations in the key).** A stratum
exists only where the source data carries an explicit annotation. The key's schema has `polarity`
(`affirmed` or `negated`) and `experiencer` (`subject`, `family_member`, `other`): both are required
for a condition, while for an observation, a medication, a procedure, and an event the schema
supplies a default (`affirmed` or `subject`) when the field is omitted. **The Owner decided on
2026-11-03 (Q-8):** an omitted field is not an explicit annotation, and no default is used. Nothing
is inferred, defaulted, fabricated, or backfilled, from a literal mention or from any other indirect
signal, and where explicit annotations are absent the strata are reported as **unavailable**. The
report would add breakdowns by stratum, derived from explicit annotations and never from a mention,
and secondary to the primary metrics:

- A **stratum** is the set of the key's statements of *t* with one value: *polarity = negated*,
  *experiencer = family_member*, and so on. The relevant places of a stratum are the places of those
  statements; a place with statements of two values is in both strata.
- A stratum has its own *P_s*, *M_s*, exact baseline, and band, computed as in sections 5 and 6 with
  the stratum's relevant passages. The metrics of a stratum use the same ranked lists as the primary
  metrics; a retrieved passage that lies in a relevant place of another stratum only is not relevant
  for this stratum.
- A query with no relevant place in a stratum is dropped for that stratum and listed. Strata have fewer
  queries than classes, so their bands are wider still (section 8); that is stated, and the strata are
  never pooled to narrow it.
- **Polarity and experiencer are never inferred from a literal mention or from the text.** A
  mention-only place has no stratum and is counted as *unstratified*. Modality and certainty, which the
  key also carries, are not named by the Owner and are not reported.
- **Availability: the strata are unavailable in M12 S6.** The retrieval evaluation reads the key
  through `KeyedItem` (`extraction/type/golden.py`), which carries neither field, and the Owner
  decided on 2026-11-03 that `KeyedItem` is not modified in S6 and that no such field is introduced.
  The comparison therefore reports the strata as **unavailable** and infers nothing in their place:
  not from a literal mention, not from the text, not from a default. This is a documented
  limitation; it does not block the retrieval methods or the primary metrics.

## 4. Metrics

Exactly the definitions of `retrieval_eval.py`, applied to a ranked list cut at *DEPTH* = 10:

- **recall@k** (k = 1, 5, 10) = (distinct relevant places with a relevant passage in the top k) /
  min(k, *P*).
- **MRR** = 1/*r* for the rank *r* of the first relevant passage, if *r* ≤ 10, otherwise 0.
- **no hit** = the query has no relevant passage in the top 10 (a count; reported, with the exact
  probability below).

## 5. The chance baseline (EV-01): exact, per query, per metric and cutoff

**EV-01 as decided:** the exact expected value of the metric under a random ranking, computed from the
number of relevant passages and the complete candidate universe of each query, separately for each
metric and each cutoff. Under a uniformly random order of the *N* passages of *U*:

    E[recall@k]  = sum over relevant places p of [1 - C(N - m_p, k) / C(N, k)] / min(k, P)      (k <= N)
    E[MRR]       = sum over r = 1 .. min(10, N - M + 1) of (1 / r) * C(N - r, M - 1) / C(N, M)
    P[no hit]    = C(N - M, 10) / C(N, 10)                                                     (0 if N - M < 10)

where *C* is the binomial coefficient, *k* is 1, 5, or 10 (a cutoff above *N* is cut to *N*), *M* is
the number of relevant passages of the query, *P* the number of relevant places, and *m_p* the
relevant passages of place *p* (*M* = the sum of the *m_p*). Fractions are exact (Python
`fractions.Fraction`) and converted to a float once, for printing and comparison.

**Worked examples** (*N* = 140 is the number of passages the existing test pins for `noise0`; the
relevant counts are invented, since no dataset was read):

| relevant passages (places) | recall@1 | recall@5 | recall@10 | E[MRR] | P[no hit] |
|---|---|---|---|---|---|
| *M* = 1, one place (*m* = 1) | 1/140 = 0.007143 | 1/28 = 0.035714 | 1/14 = 0.071429 | 0.020921 | 13/14 = 0.928571 |
| *M* = 2, two places (1, 1) | 1/70 = 0.014286 | 1/28 = 0.035714 | 1/14 = 0.071429 | 0.041116 | 1677/1946 = 0.861768 |
| *M* = 2, one place (2) | 1/70 = 0.014286 | 137/1946 = 0.070401 | 269/1946 = 0.138232 | 0.041116 | 1677/1946 = 0.861768 |
| *M* = 4, two places (3, 1) | 1/35 = 0.028571 | 6257/89516 = 0.069898 | 12179/89516 = 0.136054 | 0.079461 | 0.740976 |

Check of the first row by hand: recall@10 = 1 − C(139,10)/C(140,10) = 1 − 130/140 = 10/140 = 1/14;
E[MRR] = (1/140) · (1 + 1/2 + … + 1/10) = 2.928968/140 = 0.020921. The second and third rows have the
same *M* and so the same MRR and no-hit probability, and different recalls, because recall counts places.

**Evidence (outside the repository, not committed):** all three equal an exhaustive count over every
order, in exact fractions, for every *N* up to 6, every grouping of up to three places, every k, and
every depth (1,394 cases; the cutoff of the depth is included, which the uncut MRR checked earlier was
not). No variance is claimed. The baseline of a class is the **mean of its queries' exact values**
(linearity), so it needs no random numbers. **Baselines are per query** (the Owner's rule): each
query has its own *N*, *P*, and *M*, and the per-query table prints them with the baseline.

## 6. The chance band (EV-02): proposal, for the Owner to confirm or change

**EV-02 as decided:** permutations are deterministic and built from SHA-256, never from an
interpreter's random generator or hash seed; the count, the percentiles, the construction, and the
aggregation are specified here before the freeze and shown to the Owner. Everything below is the
**proposal**.

- **Constants.** `DOMAIN` = the ASCII text `medatlas-m12-chance-band-v1`. `SEED` = the ASCII text
  `m12-comparison-1`. *K* = 10,000 permutations per query. Percentiles 2.5 and 97.5, nearest rank.
- **The key of a passage.** For permutation *j* (an integer from 1 to *K*, in decimal without leading
  zeros or sign) of query *q* (its id, for example `m12-q001`) in dataset *d* (the dataset's `name`,
  for example `synthetic-seed1-6x4-noise0`), a passage with **passage key** *pk* has the digest

      SHA-256( DOMAIN 0x00 SEED 0x00 d 0x00 j 0x00 q 0x00 pk )

  with every field encoded as UTF-8 and the five separators the single byte 0x00. The passage key is
  `document key 0x1F segment path 0x1F start 0x1F end`, where *document key* is the dataset
  document's `key`, *segment path* is the parser's path of the segment, and *start* and *end* are the
  chunk's character offsets in the segment, in decimal. The key uses the dataset's own names and the
  chunk's offsets, so it is the same in every database; **a chunk's `id` is random and must not be
  used.** A field that contains 0x00 or 0x1F makes the run fail before any hash is taken.
- **A permutation.** The passages of *U* are ordered by their digests as 32-byte big-endian numbers,
  ascending (byte-wise comparison); a tie, which a 256-bit hash does not produce, is broken by the
  passage key's bytes. Only the first 10 of an order are needed.
- **A draw.** For permutation *j* the metric of every query of the class is computed from its *j*-th
  order (a different order for each query, because *q* is in the key), and the draw is the **mean** over
  the class's queries (`math.fsum` of the values, divided by the number of queries). The band
  therefore describes the class mean, which is the quantity that is compared.
- **Percentiles.** The *K* draws are sorted ascending. With *K* = 10,000 the lower limit *L* is the
  value at sorted position ceil(*K* · 0.025) = 250 and the upper limit *U* the value at position
  ceil(*K* · 0.975) = 9,750, counting from 1; there is no interpolation. The **half-width** is
  (*U* − *L*) / 2. Values are floats; comparisons use them unrounded and the report prints four
  decimals.
- **Its error is stated.** The report prints the band from all *K* draws and from the odd-numbered and
  the even-numbered draws separately. If the two halves do not agree on both limits to three
  decimals, *K* is multiplied by ten before the report is accepted. This rule is fixed before the run.
- **Per-query bands.** The same draws, kept per query, give a band for each single query (shown in the
  per-query table, because the Owner asked that bands be calculated per query). A single query's band
  is very wide (with *M* = 1 and *N* = 140, recall@10 is 0 or 1 and its band is [0, 1]), so it is
  shown and never used for a status or a "beats" cell; only class bands are.
- **Assumption and check.** SHA-256 behaves as a random function, so the order of the digests is a
  uniformly random permutation. The exact baseline of section 5 is the check: the mean of the draws
  must agree with it within the Monte Carlo error, and the report prints both.
- **Cost.** One digest per passage, permutation, and query: for 140 passages, 24 queries, and *K* =
  10,000 about 34 million digests per dataset (seconds). No random number generator is used.
- **Illustration of the construction (invented names; no dataset was read):** for dataset
  `synthetic-seed1-6x4-noise0`, *q* = `m12-q001`, *j* = 1, the passage key `note-a 0x1F p1 0x1F 0
  0x1F 120` has digest `a4c7666b6a65f3f6a64f05ef633fa00e4947202fe245ae513ba8c4f78269e622`, and with
  *j* = 2 it has `224210d4a82ea6c652edd781499c1fc4bfe614a392bf596233b82203a827f5a9`. For *j* = 1 the
  three passages `(note-b, p1, 0, 95)`, `(note-a, p1, 0, 120)`, `(note-a, p2, 0, 80)` are ordered in
  that sequence (digests beginning `3df7…`, `a4c7…`, `ac14…`).

**Evidence from a reference construction (outside the repository, invented numbers, not a result).**
With *N* = 140 and eight invented queries (one to four relevant passages each): the same construction
gave the same aggregates under three different `PYTHONHASHSEED` values (identical digest); at *K* =
10,000 the mean of the draws was 0.0167 for recall@1, 0.0621 for recall@5, 0.1204 for recall@10, and
0.0481 for MRR, against exact values of 0.0170, 0.0613, 0.1197, and 0.0479; and the two halves gave
the same limits for the three recalls (the halves of the MRR were not printed). It took 2.8 s for 11.2
million hashes. At *K* = 2,000 the halves did **not** agree on one limit (0.375 and 0.3125), which is
why a *K* of 10,000 is proposed.

## 7. Aggregation

Specified before the freeze, as the Owner required.

- The unit is a **(dataset, class, method, metric, cutoff)**. A class value is the mean over the class's
  queries that have at least one relevant place in the dataset; the dropped queries are listed. The
  mean is of equal weights per query.
- The baseline and the band are for **the same queries** as the value, so a class with fewer queries
  has a wider band, and a query with a different *N*, *P*, or *M* has its own exact baseline in the
  per-query table (the Owner's rule for EV-01 and EV-02).
- Datasets are never added, classes are never added to each other, strata are never added, and there is
  no all-class figure other than the `exact` control's, whose definition is the M11 baseline's.
- **Nothing is aggregated to hide a wide band.** The row of a class prints the number of its queries,
  the band, and its width, whatever they are.

## 8. Where a value stands, and "beats" (EV-03)

**Position of a value (every class, every metric, every cutoff, every method).** Let [*L*, *U*] be the
class's band for the cell. A value *v* is

- **above** if *v* > *U*;
- **below** if *v* < *L*;
- **inside** otherwise (*L* ≤ *v* ≤ *U*, the limits included).

The report prints one of the three words beside every value. It is a statement about chance only, not
about another method.

**"Beats" (EV-03, unchanged).** The Owner's rule: a result "beats" the chance baseline only when both
compared values are above their respective chance bands and their difference exceeds half the width of
the applicable band. The compared values are the values of two methods *A* and *B* in one cell, *a* and
*b*, and the procedure is:

1. the cell's band [*L*, *U*] is that of the class and metric (the same for both methods, because they
   share the queries and the universe, so "their respective bands" and "the applicable band" are the
   same band); the half-width is *h* = (*U* − *L*) / 2;
2. **A beats B** if and only if *a* > *U*, *b* > *U*, and *a* − *b* > *h* (strictly);
3. otherwise the report does **not** say that either beats the other, and prints the two positions and
   the difference *a* − *b* with *h*.

The word "beats" is used only when step 2 holds. It is not used for "A retrieved a concept that B
missed", for "A is above the band and B is not", or for any difference smaller than *h*; those are
said with the positions (for example, "A is above its band and B is inside it, difference 0.50").
Where a later design gave two methods different bands, "above their respective bands" would use each
one's own upper limit and "the applicable band" the wider one; that does not arise here.

**The limitation of small classes, stated and not averaged away.** The band of a class is the band of a
mean over its few queries, so it is wide and coarse, and the rule can be impossible to satisfy. With
the invented parameters *N* = 140 and one relevant passage per query (a single query's recall@10 is a
hit with probability 1/14), the exact band of a class's recall@10 and the pairs of values that could
ever satisfy the rule are:

| queries in the class | band [*L*, *U*] | half-width *h* | hits needed to be above | pairs (*a*, *b*) with "*A* beats *B*" |
|---|---|---|---|---|
| 3 | [0, 0.333] | 0.167 | 2 of 3 | only 3/3 against 2/3 |
| 4 | [0, 0.500] | 0.250 | 3 of 4 | **none** (both need ≥ 3/4, so *a* − *b* ≤ 0.25 = *h*, not above it) |
| 5 | [0, 0.400] | 0.200 | 3 of 5 | only 5/5 against 3/5 |
| 8 | [0, 0.250] | 0.125 | 3 of 8 | ten pairs |
| 41 | [0, 0.146] | 0.073 | 7 of 41 | many |
| 55 | [0.018, 0.145] | 0.064 | 9 of 55 | many |

The draft's classes have three to five queries, and a query dropped for a dataset (no relevant place)
makes a class smaller. **A class of three to five queries has a wide, coarse, and unstable band:** one
more or one fewer query, one more relevant passage, or one dropped query moves the band by a whole
step. A class of four may never be able to show "beats" at all. The report states this under every
such row and does not pool classes or datasets to narrow it. Whether to enlarge the classes, or to
report positions and differences without "beats" for the small ones, is the Owner's (Q-2).

## 9. Relevance, the disagreement counts, and the strata (EV-04)

- The **primary metrics** (section 4) use *R_key* only.
- Per query the report gives |*R_key*|, the number of places with a literal mention, and the three
  counts **both**, **key only** (a place with a key statement and no mention: the key's own check is a
  substring, so a key can list `edema` for a quote that holds only `oedema`), and **mention only**
  (a place with a mention the key does not list). These are **descriptive counts** and nothing more:
  the disagreement is stated explicitly, per concept by the T7 counts (a diagnostic) and per query by
  the places.
- A passage retrieved in the top k that lies in a **mention-only** place is counted as **not relevant**
  in the primary metrics and is reported as a count (a literal mention alone does not make a passage
  relevant).
- **No metric is derived from literal mentions** (the Owner, 2026-11-03): no recall, MRR, no-hit,
  baseline, band, or "beats" cell is computed with the places that have a mention as a relevant set,
  and none is kept as a later option in this draft.
- **Polarity and experiencer:** the strata of section 3, derived from the key only, each with its own
  baseline and band, are **unavailable** in this implementation (section 3, *Availability*).
- ADR-0025 D13 and O-3 said that every mention counts as relevant. The Owner resolved that on
  2026-11-03 (fifth and sixth addenda): EV-04 supersedes them for primary relevance, and a mention is
  a count. This draft follows the addenda.

## 10. The report

For each dataset, a header (dataset name, version, and SHA-256; generator version; model identifier;
k, depths, cutoffs; *N*; coverage; the specification and query-set identities; the run condition
of section 1) and then, for each class
and method: the number of queries, the metrics, the chance baseline, the band (with the two halves and
its width), the position of each value (above, inside, below), and the "beats" cells with the
differences; a per-query table of *N*, *P*, *M*, the exact baselines, the per-query bands, and the
disagreement counts; the list of dropped queries; the strata (reported as unavailable, section 3); and the property check for
`absent_concept`. `passages.total` is **not compared** across modes (it counts different things,
D-03). A hybrid hit is attributed to a method by its `contributions` (D-04). Counts and rates only: no
query text and no word of a document, as every report of the harness.

## 11. Freeze manifest and hash procedure (proposal)

Nothing is frozen by this draft, and no hash of a file in this directory is an approved hash. When the
Owner has reviewed the draft and decided the open points:

1. The Owner states which version of the specification and of the queries is approved, and the values
   of *K*, the percentiles, `DOMAIN`, and `SEED`.
2. The approved query set is written as a **new file**, `m12-comparison-queries-v1.json` (a change after
   that is a new version, as for every dataset), and the specification as a new file; this draft is not
   edited into them.
3. A read-only script, authorised separately, resolves for each dataset and query the relevant places,
   *N*, *P*, *M*, the strata, and the whole-word verification of the absent concepts, and writes them
   to a **resolution file** that the Owner reviews like the queries (it is the thing the baseline and
   the band are computed from).
4. The identity is recorded in a **freeze manifest**, `m12-comparison-freeze-manifest.json`, which
   holds: the file names and the SHA-256 of their bytes (`shasum -a 256 <file>`, no normalisation) for
   the queries, the specification, and the resolution file; the SHA-256 of the two dataset files, of
   the T7 script, and of its recorded output if the Owner has it recorded (a diagnostic record, not
   an input of any metric); the generator version; `DOMAIN`, `SEED`, *K*, the
   percentiles, and the cutoffs; and the Owner's approval (date and the words of the instruction).
5. A pure test recomputes each hash from the files and fails on a difference. A frozen file is never
   edited; it is replaced by a new version.
6. Only after that may the evaluation be run, and only with the grants that the run needs (a G-DB for
   a scratch database, a G-EVAL for the run): neither exists. The run is made against an isolated
   evaluation database with no concurrent writer, which the operator guarantees (section 1).

## 12. What the Owner is asked to decide before the freeze

Each question has the assistant's proposed resolution; none is decided until the Owner says so.

| ID | Question | Status | Proposed resolution |
|---|---|---|---|
| Q-1 (EV-02) | *K*, the percentiles, the seed and domain strings, the nearest-rank rule, the construction, and the rule for the two halves (section 6). | Open: the Owner has approved none of the numbers or strings. | *K* = 10,000; percentiles 2.5 and 97.5 by nearest rank (positions 250 and 9,750); `DOMAIN` = `medatlas-m12-chance-band-v1`; `SEED` = `m12-comparison-1`; the halves rule of section 6. |
| Q-2 (EV-03) | The reading of "above their respective bands" and "the applicable band", the class size, and the report of small classes. | **Partly decided 2026-11-03:** EV-03 stays unchanged; every cell reports above, inside, or below; "beats" only under the full rule; the limitation is stated. Open: the class sizes. | Keep the 24 queries and the class sizes (3 to 5) as a first set, state the limitation under every row (section 8), and add queries to the classes the Owner wants to be able to compare. |
| Q-3 (EV-04) | Whether a metric that counts a literal mention as relevant is reported. | **Closed 2026-11-03:** S-1 (the key is primary, disagreements are reported) and the Owner's later decision that a literal mention is count-only and descriptive; no metric is derived from it. | Report the counts (both, key only, mention only), and nothing computed from them. |
| Q-4 | The candidate universe of section 3 (every passage of the batch, all subjects, no filter). | Open. | As in section 3; it is the one the harness already searches. |
| Q-5 | The wording of the 24 queries and the class sizes; that a query with no relevant place in a dataset is dropped for that dataset and listed. | Open: the wording is not approved. | As in `m12-comparison-queries-v0-draft.json`; the `lay_restatement` queries are the Owner's alone. |
| Q-6 | What the `absent_concept` check reports (section 2). | Open. | Passages returned and top score per method and concept, excluded from every metric, status, and "beats" cell. |
| Q-7 | Where the output of T7 is recorded in the repository, if at all (EV-06). | **T7 run on 2026-11-03 under AR-2 (the output went to the Owner, not to the repository). Decided 2026-11-03: T7 is a diagnostic only.** Open: whether the output is recorded, and where, as a diagnostic record. | If the Owner wants it recorded, record the complete output, with the script's and the inputs' SHA-256, in a repository document the Owner names (a proposal: a section of the planning record), labelled a diagnostic. |
| Q-8 | Whether an omitted `polarity` or `experiencer` in the key counts as an explicit annotation. | **Decided 2026-11-03 by the Owner (confirmed on the review of the v3 diff): no.** An omitted field is not an explicit annotation and no schema default is used; strata exist only where the source data carries an explicit annotation, and are otherwise unavailable. `KeyedItem` is not modified in S6, so in S6 the strata are unavailable. Closed. | None: there is nothing to resolve in S6. |

## 13. What this draft does not do

It does not freeze or hash anything as approved, run an evaluation, resolve a relevant place, or use a
database, a model, or the network. It reads no dataset (probe T7 was run separately, under its own
authorisation, and its output is not recorded here). It adds no code that computes a band: the
construction in section 6 exists only as a reference outside the repository.
