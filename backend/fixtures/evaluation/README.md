# Evaluation datasets

**Everything in this directory is synthetic.** The datasets were written by hand for testing the
evaluation harness. No real person, patient, or document was used as a source. Nothing here is medical,
and nothing here may be replaced with real data (see `AGENTS.md`, "Synthetic data only").

| File | Purpose |
|---|---|
| `extraction-golden-v1.json` (M5a) | Fourteen invented notes with a hand-authored answer key (the conditions a careful reader would list), for scoring condition extraction. The only fixture here with expected outputs; the key is read by the evaluation and never by the pipeline |
| `toy-structured-output.json` | Eight invented pantry notes (no medical content) for checking that structured output is requested, validated, retried, and recorded |

A dataset file declares `"synthetic": true`, and loading refuses one that does not. A dataset is
**immutable once loaded**: changing a case means raising `version`, because loading changed content under
the same name and version is refused. A dataset holds inputs only; it has no expected outputs. Format and
commands: [`docs/EVALUATION.md`](../../../docs/EVALUATION.md).
