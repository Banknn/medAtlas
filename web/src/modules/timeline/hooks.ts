import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { getTimeline, type TimelineQuery } from "./api";

/**
 * A subject's timeline. While a changed filter loads, the previous answer stays on screen (marked as
 * stale by `isPlaceholderData`), so the page does not flash empty between two filters. The key starts
 * with `facts` so that a decision or a new extraction, which invalidate facts, refresh it too.
 */
export function useTimeline(subjectId: string, query: TimelineQuery) {
  return useQuery({
    queryKey: ["facts", "timeline", subjectId, query],
    queryFn: ({ signal }) => getTimeline(subjectId, query, signal),
    placeholderData: keepPreviousData,
  });
}
