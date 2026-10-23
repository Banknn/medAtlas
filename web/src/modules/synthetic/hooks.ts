import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createBatch, getBatch, listBatches } from "./api";

export function useBatches() {
  return useInfiniteQuery({
    queryKey: ["synthetic", "batches"],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) => listBatches(pageParam, signal),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export function useBatch(batchId: string | undefined) {
  return useQuery({
    queryKey: ["synthetic", "batch", batchId],
    queryFn: ({ signal }) => getBatch(batchId ?? "", signal),
    enabled: batchId !== undefined,
  });
}

export function useCreateBatch() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createBatch,
    // A batch adds subjects and documents, so their lists are stale too.
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ["synthetic"] }),
        queryClient.invalidateQueries({ queryKey: ["subjects"] }),
        queryClient.invalidateQueries({ queryKey: ["documents"] }),
      ]),
  });
}
