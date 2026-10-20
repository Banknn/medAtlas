import {
  type QueryClient,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import type { FactType, VerificationState } from "@/components/fact/types";
import {
  type Correction,
  type DecisionKind,
  decideFact,
  getFactHistory,
  getReviewItem,
  listReviewFacts,
} from "./api";

const reviewKey = ["review"] as const;
const listKey = (state: VerificationState, factType: FactType | undefined) =>
  [...reviewKey, "list", state, factType ?? null] as const;
const itemKey = (factId: string) => [...reviewKey, "item", factId] as const;
const historyKey = (factId: string) => [...reviewKey, "history", factId] as const;

/** The facts in one state, a page at a time. */
export function useReviewFacts(state: VerificationState, factType: FactType | undefined) {
  return useInfiniteQuery({
    queryKey: listKey(state, factType),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) => listReviewFacts(state, factType, pageParam, signal),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

/** One fact and the document it is from. Asked of the API by id, so a link to a fact always opens it. */
export function useReviewItem(factId: string | undefined) {
  return useQuery({
    queryKey: itemKey(factId ?? ""),
    queryFn: ({ signal }) => getReviewItem(factId ?? "", signal),
    enabled: factId !== undefined,
  });
}

export function useFactHistory(factId: string, enabled: boolean) {
  return useQuery({
    queryKey: historyKey(factId),
    queryFn: ({ signal }) => getFactHistory(factId, signal),
    enabled,
  });
}

/**
 * What a decision makes stale: every list of review facts, the fact and its history, and the facts
 * shown on a version's page (their key starts with "documents").
 */
function refreshAfterDecision(queryClient: QueryClient, factId: string) {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: [...reviewKey, "list"] }),
    queryClient.invalidateQueries({ queryKey: itemKey(factId) }),
    queryClient.invalidateQueries({ queryKey: historyKey(factId) }),
    queryClient.invalidateQueries({ queryKey: ["documents"] }),
  ]);
}

export interface DecisionInput {
  factId: string;
  decision: DecisionKind;
  /** The review item's `decision_number` as the reviewer last saw it. */
  expectedDecisionNumber: number | null;
  reason?: string;
  correction?: Correction;
}

export function useDecideFact() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ factId, ...request }: DecisionInput) => decideFact(factId, request),
    onSettled: (_result, _error, input) => refreshAfterDecision(queryClient, input.factId),
  });
}
