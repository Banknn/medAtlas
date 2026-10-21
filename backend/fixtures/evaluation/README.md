# Evaluation datasets

**Everything in this directory is synthetic.** The datasets were written by hand for testing the
evaluation harness. No real person, patient, or document was used as a source. Nothing here is medical,
and nothing here may be replaced with real data (see `AGENTS.md`, "Synthetic data only").

| File | Purpose |
|---|---|
| `mapping-golden-v1.json` (M7) | 48 invented wordings of conditions, measurements, medicines, and units with a hand-authored answer key (the concept a careful reader would choose, or none, and how it should be reached), and for the wordings the rules do not match, the reply a recorded "model" gives, some deliberately wrong. The key is checked against the loaded terminology and the matching rules when it is evaluated, and is read by the evaluation and never by the pipeline |
| `extraction-golden-v2.json` (M5b) | 29 invented notes with a hand-authored answer key: the conditions, observations, and medication statements a careful reader would list, and the time of each observation and medication statement (checked against the deterministic resolver when the file is read). The fourteen notes of v1 are in it unchanged, annotating conditions only. The key is read by the evaluation and never by the pipeline |
| `extraction-golden-v1.json` (M5a) | Fourteen invented notes with a hand-authored answer key (the conditions only). Kept unchanged as the M5a baseline: the M5b tests hold the conditions the new pipeline finds in these notes to M5a's own numbers |
| `toy-structured-output.json` | Eight invented pantry notes (no medical content) for checking that structured output is requested, validated, retried, and recorded |

A dataset file declares `"synthetic": true`, and loading refuses one that does not. A dataset is
**immutable once loaded**: changing a case means raising `version`, because loading changed content under
the same name and version is refused. A dataset holds inputs only; it has no expected outputs. Format and
commands: [`docs/EVALUATION.md`](../../../docs/EVALUATION.md).
