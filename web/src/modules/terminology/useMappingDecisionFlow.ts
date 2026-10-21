import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { ProblemError } from "@/core/api/problem";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import type { MappingDecisionKind, ReviewDetail } from "./api";
import { useDecideMapping } from "./hooks";

/** What just happened, so it can be said and, for a decision, undone. */
export interface MappingDecided {
  decision: MappingDecisionKind;
  mappingId: string;
  decisionNumber: number;
}

export type MappingDecisionMode = "idle" | "reject";

export interface MappingDecisionFlow {
  mode: MappingDecisionMode;
  busy: boolean;
  error: string | undefined;
  openReject: () => void;
  cancel: () => void;
  /** Forget a failed attempt and any open form (when another mapping is opened). */
  reset: () => void;
  verify: (item: ReviewDetail) => void;
  reject: (item: ReviewDetail, reason: string) => void;
  reopen: (item: ReviewDetail) => void;
  /** Reopen the mapping just decided, as the decision it follows. */
  undo: (decided: MappingDecided) => void;
}

/**
 * The reviewer's decisions about a mapping as one flow: whether the reject form is open, whether a
 * decision is being saved, and what went wrong if it was refused. Every decision names the
 * `decision_number` of the review item the reviewer saw, so a mapping decided somewhere else
 * meanwhile is refused instead of overwritten. A mapping is not corrected: if the concept is wrong,
 * the reviewer rejects it.
 */
export function useMappingDecisionFlow(
  onDecided: (decided: MappingDecided, item: ReviewDetail | undefined) => void,
): MappingDecisionFlow {
  const { t } = useTranslation();
  const decide = useDecideMapping();
  const errorMessage = useErrorMessage();
  // The shared messages for these two codes speak of a fact; a mapping has its own words.
  const message = (error: unknown) => {
    if (error instanceof ProblemError && error.code === "decision_conflict") {
      return t("mappingReview.error.decision_conflict");
    }
    if (error instanceof ProblemError && error.code === "invalid_transition") {
      return t("mappingReview.error.invalid_transition");
    }
    return errorMessage(error);
  };
  const [mode, setMode] = useState<MappingDecisionMode>("idle");
  const { reset: resetMutation } = decide;

  const reset = useCallback(() => {
    resetMutation();
    setMode("idle");
  }, [resetMutation]);

  function run(
    item: ReviewDetail | undefined,
    mappingId: string,
    expected: number | null,
    decision: MappingDecisionKind,
    reason?: string,
  ) {
    decide.mutate(
      { mappingId, decision, expectedDecisionNumber: expected, reason },
      {
        onSuccess: (result) => {
          setMode("idle");
          onDecided({ decision, mappingId, decisionNumber: result.decision.decision_number }, item);
        },
      },
    );
  }

  return {
    mode,
    busy: decide.isPending,
    error: decide.isError ? message(decide.error) : undefined,
    openReject: () => {
      decide.reset();
      setMode("reject");
    },
    cancel: reset,
    reset,
    verify: (item) => run(item, item.mapping.id, item.decision_number, "verify"),
    reject: (item, reason) => run(item, item.mapping.id, item.decision_number, "reject", reason),
    reopen: (item) => run(item, item.mapping.id, item.decision_number, "reopen"),
    undo: (decided) => run(undefined, decided.mappingId, decided.decisionNumber, "reopen"),
  };
}
