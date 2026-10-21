import {
  type QueryClient,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  type ConceptDomain,
  decideMapping,
  getMappingHistory,
  getReviewMapping,
  listNormalizationRuns,
  listReviewMappings,
  listSystems,
  listVersionMappings,
  type MappingDecisionKind,
  type MappingField,
  type MappingState,
  searchConcepts,
  startNormalization,
} from "./api";
import { NORMALIZATION_POLL_INTERVAL_MS } from "./polling";
import { normalizationState } from "./runState";

const runsKey = (documentId: string, versionId: string) =>
  ["documents", documentId, "versions", versionId, "normalization-runs"] as const;
const reviewKey = ["mapping-review"] as const;
const listKey = (state: MappingState, field: MappingField | undefined) =>
  [...reviewKey, "list", state, field ?? null] as const;
const itemKey = (mappingId: string) => [...reviewKey, "item", mappingId] as const;
const historyKey = (mappingId: string) => [...reviewKey, "history", mappingId] as const;

/** A version's normalizations, asked for again every few seconds for as long as one is unfinished. */
export function useNormalizationRuns(documentId: string, versionId: string) {
  return useQuery({
    queryKey: runsKey(documentId, versionId),
    queryFn: ({ signal }) => listNormalizationRuns(versionId, signal),
    refetchInterval: (query) =>
      query.state.data && normalizationState(query.state.data).active
        ? NORMALIZATION_POLL_INTERVAL_MS
        : false,
  });
}

export function useStartNormalization(documentId: string, versionId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => startNormalization(documentId, versionId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: runsKey(documentId, versionId) }),
  });
}

/**
 * The mappings of a version. The key holds the latest successful normalization, so when a new one
 * finishes the list is fetched again. It waits (`enabled`) until the runs are known.
 */
export function useVersionMappings(
  documentId: string,
  versionId: string,
  latestSucceededId: string | undefined,
  { enabled, includeRejected }: { enabled: boolean; includeRejected: boolean },
) {
  return useInfiniteQuery({
    queryKey: [
      "documents",
      documentId,
      "versions",
      versionId,
      "mappings",
      latestSucceededId ?? null,
      includeRejected,
    ],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) =>
      listVersionMappings(documentId, versionId, pageParam, includeRejected, signal),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    enabled,
  });
}

/** The coding systems that are loaded. */
export function useSystems() {
  return useQuery({
    queryKey: ["terminology", "systems"],
    queryFn: ({ signal }) => listSystems(signal),
  });
}

/** Concepts matching a search, a page at a time. */
export function useConcepts(filters: {
  text: string;
  domain: ConceptDomain | undefined;
  system: string | undefined;
}) {
  return useInfiniteQuery({
    queryKey: [
      "terminology",
      "concepts",
      filters.text,
      filters.domain ?? null,
      filters.system ?? null,
    ],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) => searchConcepts(filters, pageParam, signal),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

/** The mappings in one state, a page at a time. */
export function useReviewMappings(state: MappingState, field: MappingField | undefined) {
  return useInfiniteQuery({
    queryKey: listKey(state, field),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) => listReviewMappings(state, field, pageParam, signal),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

/** One mapping with its fact. Asked of the API by id, so a link to a mapping always opens it. */
export function useReviewMapping(mappingId: string | undefined) {
  return useQuery({
    queryKey: itemKey(mappingId ?? ""),
    queryFn: ({ signal }) => getReviewMapping(mappingId ?? "", signal),
    enabled: mappingId !== undefined,
  });
}

export function useMappingHistory(mappingId: string, enabled: boolean) {
  return useQuery({
    queryKey: historyKey(mappingId),
    queryFn: ({ signal }) => getMappingHistory(mappingId, signal),
    enabled,
  });
}

/** What a decision makes stale: the review lists, the mapping and its history, and a version's mappings. */
function refreshAfterDecision(queryClient: QueryClient, mappingId: string) {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: [...reviewKey, "list"] }),
    queryClient.invalidateQueries({ queryKey: itemKey(mappingId) }),
    queryClient.invalidateQueries({ queryKey: historyKey(mappingId) }),
    queryClient.invalidateQueries({ queryKey: ["documents"] }),
  ]);
}

export interface MappingDecisionInput {
  mappingId: string;
  decision: MappingDecisionKind;
  /** The review item's `decision_number` as the reviewer last saw it. */
  expectedDecisionNumber: number | null;
  reason?: string;
}

export function useDecideMapping() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ mappingId, ...request }: MappingDecisionInput) =>
      decideMapping(mappingId, request),
    onSettled: (_result, _error, input) => refreshAfterDecision(queryClient, input.mappingId),
  });
}
