import type { StatusTone } from "@/components/StatusIndicator";
import type { ProcessingRun } from "./api";

/** How each status of a run is shown: a finished run is good or bad, an unfinished one is just a state. */
export const RUN_STATUS_TONES: Record<ProcessingRun["status"], StatusTone> = {
  queued: "neutral",
  running: "neutral",
  succeeded: "positive",
  failed: "critical",
};

export interface ParseState {
  /** The most recent run, whatever became of it. */
  latest: ProcessingRun | undefined;
  /** The most recent run that succeeded: the one whose text is read by default. */
  latestSucceeded: ProcessingRun | undefined;
  /** Whether a run is still waiting for, or being worked on by, the worker. */
  active: boolean;
}

/** What the screen needs to know about a version's parses. `runs` is newest first, as the API sends it. */
export function parseState(runs: readonly ProcessingRun[]): ParseState {
  return {
    latest: runs[0],
    latestSucceeded: runs.find((run) => run.status === "succeeded"),
    active: runs.some((run) => run.status === "queued" || run.status === "running"),
  };
}
