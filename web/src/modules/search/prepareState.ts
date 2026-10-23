import type { StatusTone } from "@/components/StatusIndicator";
import type { ChunkRun } from "./api";

/** How each status of a run is shown: a finished run is good or bad, an unfinished one is a state. */
export const PREPARE_STATUS_TONES: Record<ChunkRun["status"], StatusTone> = {
  queued: "neutral",
  running: "neutral",
  succeeded: "positive",
  failed: "critical",
};

export interface PrepareState {
  /** The most recent preparation, whatever became of it. */
  latest: ChunkRun | undefined;
  /** Whether a run is still waiting for, or being worked on by, the worker. */
  active: boolean;
}

/** What the screen needs to know about a version's preparations. `runs` is newest first. */
export function prepareState(runs: readonly ChunkRun[]): PrepareState {
  return {
    latest: runs[0],
    active: runs.some((run) => run.status === "queued" || run.status === "running"),
  };
}
