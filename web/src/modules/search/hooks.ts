import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  getDocumentSubject,
  listChunkRuns,
  listEmbedRuns,
  type SearchQuery,
  searchSubject,
  startChunking,
  startEmbedding,
} from "./api";
import { embedState } from "./embedState";
import { PREPARE_POLL_INTERVAL_MS } from "./polling";
import { prepareState } from "./prepareState";

/**
 * One search of one subject. It runs only when there are words to look for. While a changed search
 * loads, the previous answer stays on screen (marked stale by `isPlaceholderData`), so the page does
 * not flash empty between two filters. The key starts with `facts` so that a decision, which
 * invalidates facts, refreshes it too; a new preparation invalidates it explicitly.
 */
export function useSearch(subjectId: string, query: SearchQuery) {
  return useQuery({
    queryKey: ["facts", "search", subjectId, query],
    queryFn: ({ signal }) => searchSubject(subjectId, query, signal),
    enabled: query.q !== "",
    placeholderData: keepPreviousData,
    // A search is a question, not a place: asking again for the same words is cheap and current.
    staleTime: 0,
  });
}

const runsKey = (documentId: string, versionId: string) =>
  ["documents", documentId, "versions", versionId, "chunk-runs"] as const;

/** A version's preparations, asked for again every few seconds for as long as one is unfinished. */
export function useChunkRuns(documentId: string, versionId: string) {
  return useQuery({
    queryKey: runsKey(documentId, versionId),
    queryFn: ({ signal }) => listChunkRuns(versionId, signal),
    refetchInterval: (query) =>
      query.state.data && prepareState(query.state.data).active ? PREPARE_POLL_INTERVAL_MS : false,
  });
}

export function useStartChunking(documentId: string, versionId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => startChunking(documentId, versionId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: runsKey(documentId, versionId) }),
  });
}

/** The subject a document has (or none). Shares the "documents" key prefix, so a change refreshes it. */
export function useDocumentSubject(documentId: string) {
  return useQuery({
    queryKey: ["documents", documentId, "search-subject"],
    queryFn: ({ signal }) => getDocumentSubject(documentId, signal),
  });
}

const embedKey = (documentId: string, versionId: string) =>
  ["documents", documentId, "versions", versionId, "embed-runs"] as const;

/** A version's embeddings, asked for again every few seconds for as long as one is unfinished. */
export function useEmbedRuns(documentId: string, versionId: string) {
  return useQuery({
    queryKey: embedKey(documentId, versionId),
    queryFn: ({ signal }) => listEmbedRuns(versionId, signal),
    refetchInterval: (query) =>
      query.state.data && embedState(query.state.data, []).active
        ? PREPARE_POLL_INTERVAL_MS
        : false,
  });
}

export function useStartEmbedding(documentId: string, versionId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => startEmbedding(documentId, versionId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: embedKey(documentId, versionId) }),
  });
}
