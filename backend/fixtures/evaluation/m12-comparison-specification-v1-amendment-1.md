# M12 comparison specification v1, amendment 1: exact arithmetic (DRAFT, 2026-11-03)

**Status: a draft amendment. It is written by the assistant from the Owner's decision 5 of 2026-11-03 and has not been
reviewed by the Owner as text.** It does not freeze anything, it is not listed in the freeze manifest, and no test pins
it. The Owner's decision is what it carries; the wording is the assistant's, and the Owner may change it. Its SHA-256 is
recorded in the decision sheet (`docs/reviews/M12-decisions.md`, section 6.43) so that this file can be identified, which is
not an approval of the wording.

**What it amends, and what it does not.** The frozen files `m12-comparison-queries-v1.json`,
`m12-comparison-specification-v1.md`, `m12-comparison-resolution-v1.json`, and `m12-comparison-freeze-manifest.json` are
untouched, byte for byte (the manifest keeps `comparison_run: false`, which was true when it was written). This text
amends only the arithmetic named below. K, the percentiles and the nearest-rank rule, `DOMAIN` and `SEED`, the 24 queries,
the candidate universe, the rule that K is multiplied by ten when the odd and the even halves disagree, the treatment of
literal mentions, the strata, and every other sentence of specification v1 stand as frozen.

## The decision (the Owner, 2026-11-03, item 5)

Exact rational arithmetic is accepted for baseline values and for strict comparison decisions where the underlying values
are rational. Floating-point rounding must not decide a strict boundary condition: `0.8 - 0.6 > 0.2` is true in binary
floating point and must not be taken as true for 4/5 - 3/5 > 1/5. Floating-point values may be used for display or for
explicitly approximate diagnostics and must not override the exact comparison.

## The sentences of specification v1 that this changes

| Where in v1 | v1 says | Amendment 1 says |
|---|---|---|
| section 5 (the exact baseline) | "Fractions are exact (Python `fractions.Fraction`) and converted to a float once, for printing and comparison." | The fractions stay exact for every comparison. A float is made only for printing. |
| section 6 (the draws) | the value of a metric under a permutation is a float; a class's mean is "`math.fsum` of the values, divided by the number of queries" | The value of each metric of one query under one permutation is a rational (a recall is found over `min(k, P)` with k at most 10, and a reciprocal rank is 1 over a rank of at most 10), so it is a whole number of 1/2520 (2520 is the least common multiple of 1 to 10). A class's mean is the exact sum of those whole numbers over 2520 times the number of queries. |
| section 6 (the band) | "Values are floats; comparisons use them unrounded and the report prints four decimals." | The draws are sorted as exact values; the limits are the exact values at the nearest ranks (positions 250 and 9,750 for K = 10,000); the half-width h is (U - L) / 2, exact. The check of the two halves rounds the exact limits to three decimals (half to even). The report prints four decimals of the exact value. |
| section 8 (the position of a value) | above if v > U, below if v < L, inside otherwise | The same rule on exact values. |
| section 8 ("beats", EV-03) | A beats B if and only if a > U, b > U, and a - b > h, strictly | The same rule on exact values: the difference is exact, and a difference equal to h is not above h. |

## The case that shows why

Section 8 of v1 says that for a class of five queries with the band [0, 0.400] (h = 0.200), only 5/5 against 3/5 can
satisfy the rule. Taken as floats, 4/5 against 3/5 also satisfies it, because `0.8 - 0.6` is `0.20000000000000007`, which
is above `0.2`. Taken exactly, 4/5 - 3/5 = 1/5 = h, which is not above h. The exact reading is the one that agrees with v1's
own table and with the Owner's word "strictly".

## What this amendment does not say

- **It is not retroactive.** The comparison run of 2026-11-03 (`docs/reviews/M12-S6-comparison-report-2026-11-03.txt`) was
  made under specification v1 as frozen, with code that already used exact fractions, which the record disclosed on that
  day; it therefore departed from the literal text of v1 section 6. This amendment was written after that run. The run is
  **not** a run under this amendment, and **no run has been made under this amendment**.
- **It does not say that the existing results would be the same in floating point.** That was not tested (no evaluation
  was run for this amendment). The earlier sentence that the two readings print the same numbers where no value is on a
  boundary was an expectation and is withdrawn as a statement of fact.
- **It does not claim convergence or stability of any band.** One cell per dataset still has odd and even halves that
  disagree (noise 0: class misspelling, recall@10; noise 3: class spelling_variant, MRR). Those cells stay `DISAGREE` and are
  diagnostic only. Whether another multiplication of K by ten is allowed is not settled by Q2 (see section 6.43 of the
  decision sheet), and none was made.

## Relation to the frozen manifest

SHA-256 of the frozen files that this text amends, copied from the manifest for identification only:
`7380a25f213d` (queries), `6b882163a15f` (specification), `17134b628cd5` (resolution), each the first twelve characters of
the digest the manifest holds in full.
