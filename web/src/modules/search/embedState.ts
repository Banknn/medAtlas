import type { ChunkRun } from "./api";

export interface EmbedState {
  /** The most recent embedding, whatever became of it. */
  latest: ChunkRun | undefined;
  /** Whether a run is still waiting for, or being worked on by, the worker. */
  active: boolean;
  /** Whether the version has a successful preparation for search, which embedding reads. */
  prepared: boolean;
  /**
   * Whether the newest successful embedding was made from an earlier preparation than the newest
   * one. A search by meaning reads only the embeddings of the newest, so these are not read.
   */
  fromOlderPreparation: boolean;
}

/**
 * What the screen needs to know about a version's embeddings. Both lists are newest first. Which
 * model made an embedding is on the run (`provider` and `model`); whether it is the model the
 * server now uses is not known here, so "embedded with another model" is not told apart.
 */
export function embedState(
  embedRuns: readonly ChunkRun[],
  chunkRuns: readonly ChunkRun[],
): EmbedState {
  const newestPreparation = chunkRuns.find((run) => run.status === "succeeded");
  const newestEmbedding = embedRuns.find((run) => run.status === "succeeded");
  return {
    latest: embedRuns[0],
    active: embedRuns.some((run) => run.status === "queued" || run.status === "running"),
    prepared: newestPreparation !== undefined,
    fromOlderPreparation:
      newestPreparation !== undefined &&
      newestEmbedding !== undefined &&
      newestEmbedding.parent_run_id !== newestPreparation.id,
  };
}
