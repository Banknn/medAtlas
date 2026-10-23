import { api } from "@/core/api/client";
import { unwrap } from "@/core/api/problem";
import type { components } from "@/core/api/schema";

export type SyntheticBatch = components["schemas"]["SyntheticBatchResponse"];
export type NewSyntheticBatch = components["schemas"]["CreateSyntheticBatchRequest"];

// The most one request may ask for, as the API states it. The command line may ask for more.
export const MAX_SUBJECTS = 25;
export const MAX_DOCUMENTS_PER_SUBJECT = 8;
export const MAX_SEED = 2 ** 53 - 1; // what a number in the browser can hold exactly

export async function listBatches(cursor: string | undefined, signal?: AbortSignal) {
  return unwrap(
    await api.GET("/api/v1/synthetic/batches", { params: { query: { cursor } }, signal }),
  );
}

export async function getBatch(batchId: string, signal?: AbortSignal) {
  return unwrap(
    await api.GET("/api/v1/synthetic/batches/{batch_id}", {
      params: { path: { batch_id: batchId } },
      signal,
    }),
  );
}

/** `created` is false when the batch already existed in full and nothing changed. */
export async function createBatch(batch: NewSyntheticBatch) {
  const result = await api.POST("/api/v1/synthetic/batches", { body: batch });
  const created = unwrap(result);
  return { batch: created, created: result.response.status === 201 };
}
