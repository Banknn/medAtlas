import type { FactType, VerificationState } from "@/components/fact/types";
import { api } from "@/core/api/client";
import { unwrap } from "@/core/api/problem";
import type { components } from "@/core/api/schema";

type Schemas = components["schemas"];

export type ReviewItem = Schemas["ReviewItemResponse"];
export type ReviewReason = ReviewItem["reasons"][number];
export type Decision = Schemas["DecisionResponse"];
export type DecisionKind = Decision["decision"];
export type DecisionRequest = Schemas["DecisionRequest"];
export type DecisionResult = Schemas["DecisionResultResponse"];
export type FactHistory = Schemas["FactHistoryResponse"];
export type Revision = Schemas["RevisionResponse"];
/** What a reviewer sends to correct a fact: the whole content the new revision should have. */
export type Correction = NonNullable<DecisionRequest["correction"]>;

export const REVIEW_STATES: readonly VerificationState[] = [
  "unverified",
  "verified",
  "corrected",
  "rejected",
];

/**
 * A page of the facts in one verification state, with the document each is from and why it may need a
 * closer look. In the `unverified` state this is the review queue.
 */
export async function listReviewFacts(
  state: VerificationState,
  factType: FactType | undefined,
  cursor: string | undefined,
  signal?: AbortSignal,
) {
  return unwrap(
    await api.GET("/api/v1/review/facts", {
      params: { query: { state, fact_type: factType, cursor } },
      signal,
    }),
  );
}

/** One fact in any state, with the document it is from. */
export async function getReviewItem(factId: string, signal?: AbortSignal) {
  return unwrap(
    await api.GET("/api/v1/review/facts/{fact_id}", {
      params: { path: { fact_id: factId } },
      signal,
    }),
  );
}

/** Every decision and every revision of a fact, oldest first. */
export async function getFactHistory(factId: string, signal?: AbortSignal) {
  return unwrap(
    await api.GET("/api/v1/facts/{fact_id}/history", {
      params: { path: { fact_id: factId } },
      signal,
    }),
  );
}

/**
 * Record one decision. `expectedDecisionNumber` is the `decision_number` of the review item as the
 * reviewer saw it (null if nobody had decided): if someone decided meanwhile the API refuses with
 * `decision_conflict`, and the same request sent again after it succeeded is answered, not applied twice.
 */
export async function decideFact(
  factId: string,
  request: {
    decision: DecisionKind;
    expectedDecisionNumber: number | null;
    reason?: string;
    correction?: Correction;
  },
): Promise<DecisionResult> {
  return unwrap(
    await api.POST("/api/v1/facts/{fact_id}/decisions", {
      params: { path: { fact_id: factId } },
      body: {
        decision: request.decision,
        expected_decision_number: request.expectedDecisionNumber,
        reason: request.reason ?? null,
        correction: request.correction ?? null,
      },
    }),
  );
}
