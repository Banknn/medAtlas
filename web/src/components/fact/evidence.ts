import type { Fact, FactEvidence } from "./types";

/** What supports a fact: the quotes of the document it points to (not the evidence of its time). */
export function supportingEvidence(fact: Fact): FactEvidence[] {
  return fact.evidence.filter((evidence) => evidence.role === "supports");
}

/** The distinct places a fact was found, in the order they were first recorded. */
export function distinctPlaces(evidence: readonly FactEvidence[]): FactEvidence[] {
  const seen = new Set<string>();
  return evidence.filter((item) => {
    const place = `${item.segment_id}:${item.start_offset}:${item.end_offset}`;
    if (seen.has(place)) return false;
    seen.add(place);
    return true;
  });
}

/** Where an observation's or a medication statement's time is stated, if it is stated at all. */
export function timeEvidence(fact: Fact): FactEvidence | undefined {
  if (fact.fact_type === "condition") return undefined;
  return fact.evidence.find(
    (evidence) => evidence.role === "context" && evidence.id === fact.temporal.phrase_evidence_id,
  );
}
