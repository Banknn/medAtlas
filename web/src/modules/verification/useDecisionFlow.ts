import { useCallback, useState } from "react";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import type { Correction, DecisionKind, DecisionResult, ReviewItem } from "./api";
import type { DecisionMode } from "./DecisionPanel";
import { useDecideFact } from "./hooks";

/** What just happened, so it can be said and, for a decision, undone. */
export interface Decided {
  decision: DecisionKind;
  factId: string;
  decisionNumber: number;
}

export interface DecisionFlow {
  mode: DecisionMode;
  busy: boolean;
  error: string | undefined;
  open: (mode: "reject" | "correct") => void;
  cancel: () => void;
  /** Forget a failed attempt and any open form (when another fact is opened). */
  reset: () => void;
  verify: (item: ReviewItem) => void;
  reject: (item: ReviewItem, reason: string) => void;
  correct: (item: ReviewItem, correction: Correction, reason: string) => void;
  reopen: (item: ReviewItem) => void;
  /** Reopen the fact just decided, as the decision it follows. */
  undo: (decided: Decided) => void;
}

/**
 * The reviewer's decisions as one flow: which form is open, whether a decision is being saved, and
 * what went wrong if it was refused. Every decision names the `decision_number` of the review item
 * the reviewer saw (a fact itself carries none), so a fact decided somewhere else meanwhile is
 * refused instead of overwritten.
 */
export function useDecisionFlow(
  onDecided: (decided: Decided, item: ReviewItem | undefined) => void,
) {
  const decide = useDecideFact();
  const errorMessage = useErrorMessage();
  const [mode, setMode] = useState<DecisionMode>("idle");
  const { reset: resetMutation } = decide;

  const reset = useCallback(() => {
    resetMutation();
    setMode("idle");
  }, [resetMutation]);

  function run(
    item: ReviewItem | undefined,
    factId: string,
    expected: number | null,
    decision: DecisionKind,
    extra: { reason?: string; correction?: Correction } = {},
  ) {
    decide.mutate(
      { factId, decision, expectedDecisionNumber: expected, ...extra },
      {
        onSuccess: (result: DecisionResult) => {
          setMode("idle");
          onDecided(
            {
              decision,
              factId,
              decisionNumber: result.decision.decision_number,
            },
            item,
          );
        },
      },
    );
  }

  const flow: DecisionFlow = {
    mode,
    busy: decide.isPending,
    error: decide.isError ? errorMessage(decide.error) : undefined,
    open: (next) => {
      decide.reset();
      setMode(next);
    },
    cancel: reset,
    reset,
    verify: (item) => run(item, item.fact.id, item.decision_number, "verify"),
    reject: (item, reason) => run(item, item.fact.id, item.decision_number, "reject", { reason }),
    correct: (item, correction, reason) =>
      run(item, item.fact.id, item.decision_number, "correct", { reason, correction }),
    reopen: (item) => run(item, item.fact.id, item.decision_number, "reopen"),
    undo: (decided) => run(undefined, decided.factId, decided.decisionNumber, "reopen"),
  };
  return flow;
}
