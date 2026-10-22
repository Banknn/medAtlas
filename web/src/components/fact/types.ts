import type { components } from "@/core/api/schema";

/**
 * The shapes of a fact as the API returns it, shared by every screen that shows one (the facts of a
 * version, the review workspace, the timeline). A fact is one of five kinds, told apart by `fact_type`.
 */
export type ConditionFact = components["schemas"]["ConditionFactResponse"];
export type ObservationFact = components["schemas"]["ObservationFactResponse"];
export type MedicationFact = components["schemas"]["MedicationStatementFactResponse"];
export type ProcedureFact = components["schemas"]["ProcedureFactResponse"];
export type EventFact = components["schemas"]["EventFactResponse"];
export type Fact = ConditionFact | ObservationFact | MedicationFact | ProcedureFact | EventFact;
export type FactType = Fact["fact_type"];
export type FactEvidence = components["schemas"]["FactEvidenceResponse"];
export type Temporal = components["schemas"]["TemporalResponse"];
/** One decision a person made about a fact, and one revision of its content (revision 1 is the original). */
export type Decision = components["schemas"]["DecisionResponse"];
export type Revision = components["schemas"]["RevisionResponse"];
/** What a person has done with a fact. Only a decision moves it off `unverified`. */
export type VerificationState = Fact["verification_state"];

export const FACT_TYPES: readonly FactType[] = [
  "condition",
  "observation",
  "medication_statement",
  "procedure",
  "event",
];
