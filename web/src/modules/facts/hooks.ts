import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  type FactType,
  getSubjectState,
  listExtractionRuns,
  listFacts,
  startExtraction,
} from "./api";
import { extractionState } from "./extractionState";
import { EXTRACTION_POLL_INTERVAL_MS } from "./polling";

const runsKey = (documentId: string, versionId: string) =>
  ["documents", documentId, "versions", versionId, "extraction-runs"] as const;

/** A version's extractions, asked for again every few seconds for as long as one is unfinished. */
export function useExtractionRuns(documentId: string, versionId: string) {
  return useQuery({
    queryKey: runsKey(documentId, versionId),
    queryFn: ({ signal }) => listExtractionRuns(versionId, signal),
    refetchInterval: (query) =>
      query.state.data && extractionState(query.state.data).active
        ? EXTRACTION_POLL_INTERVAL_MS
        : false,
  });
}

/**
 * The facts of a version. The key holds the latest successful extraction, so when a new one finishes
 * the list is fetched again (its facts may include new ones, and old ones gain evidence). It waits
 * (`enabled`) until the extractions are known, so it does not ask once for the key it is about to
 * leave.
 */
export function useFacts(
  documentId: string,
  versionId: string,
  latestSucceededId: string | undefined,
  {
    enabled,
    factType,
    includeRejected = false,
  }: { enabled: boolean; factType?: FactType; includeRejected?: boolean },
) {
  return useInfiniteQuery({
    queryKey: [
      "documents",
      documentId,
      "versions",
      versionId,
      "facts",
      latestSucceededId ?? null,
      factType ?? null,
      includeRejected,
    ],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) =>
      listFacts(documentId, versionId, pageParam, factType, includeRejected, signal),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    enabled,
  });
}

export function useStartExtraction(documentId: string, versionId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => startExtraction(documentId, versionId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: runsKey(documentId, versionId) }),
  });
}

/** Whether the document is assigned to a subject. Shares the "documents" key prefix, so a change refreshes it. */
export function useSubjectState(documentId: string) {
  return useQuery({
    queryKey: ["documents", documentId, "subject-state"],
    queryFn: ({ signal }) => getSubjectState(documentId, signal),
  });
}
