import type { StatusTone } from "@/components/StatusIndicator";
import type { NormalizationRun } from "./api";

/** How each status of a run is shown: a finished run is good or bad, an unfinished one is a state. */
export const RUN_STATUS_TONES: Record<NormalizationRun["status"], StatusTone> = {
  queued: "neutral",
  running: "neutral",
  succeeded: "positive",
  failed: "critical",
};

export interface NormalizationState {
  /** The most recent run, whatever became of it. */
  latest: NormalizationRun | undefined;
  /** The most recent run that succeeded: the one whose result the list is current with. */
  latestSucceeded: NormalizationRun | undefined;
  /** Whether a run is still waiting for, or being worked on by, the worker. */
  active: boolean;
}

/** What the screen needs to know about a version's normalizations. `runs` is newest first. */
export function normalizationState(runs: readonly NormalizationRun[]): NormalizationState {
  return {
    latest: runs[0],
    latestSucceeded: runs.find((run) => run.status === "succeeded"),
    active: runs.some((run) => run.status === "queued" || run.status === "running"),
  };
}
