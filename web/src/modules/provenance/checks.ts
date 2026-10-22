/**
 * The codes of the backend's integrity checks (ADR-0022). Each has its title and its description in
 * the locale files under `health.check.<code>`, and naming them here lets the compiler confirm that
 * both languages have the text. A test of the backend compares this list with its own catalog, so a
 * check added there cannot be forgotten here; a code this list lacks is shown as the code itself.
 */
export const CHECK_CODES = [
  "quote.span_text",
  "references.evidence_targets",
  "references.span_segment",
  "references.segment_source",
  "references.run_inputs",
  "references.decision_targets",
  "references.revision_content",
  "references.content_revision",
  "references.invocation_targets",
  "references.unused_span",
  "completeness.fact_producer",
  "completeness.first_revision",
  "completeness.fact_support",
  "completeness.evidence_scope",
  "completeness.evidence_call",
  "completeness.time_context",
  "state.latest_decision",
  "state.decision_chain",
  "state.revision_numbers",
  "state.correction_decision",
  "state.payload",
] as const;

export type CheckCode = (typeof CHECK_CODES)[number];

export function isCheckCode(code: string): code is CheckCode {
  return (CHECK_CODES as readonly string[]).includes(code);
}
