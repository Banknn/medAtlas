import type { FactType, VerificationState } from "@/components/fact/types";
import { api } from "@/core/api/client";
import { unwrap } from "@/core/api/problem";
import type { components } from "@/core/api/schema";

export type TimelineResponse = components["schemas"]["TimelineResponse"];
export type TimelineItem = TimelineResponse["items"][number];
export type UndatedReason = NonNullable<TimelineItem["placement"]["undated_reason"]>;

/** The most facts one request returns; the API cuts the list there and says so. */
export const TIMELINE_LIMIT = 500;

/** What the timeline is narrowed to. An empty list or no date means "everything". */
export interface TimelineQuery {
  factTypes: readonly FactType[];
  /** Only these states; nothing means every state but rejected, as the API's default view. */
  states: readonly VerificationState[];
  /** Days, `YYYY-MM-DD`; a dated fact whose period overlaps the range is kept. */
  from?: string;
  to?: string;
}

/**
 * A subject's facts in the order of the time each says it happened: dated facts first, then those that
 * have no place on the line, each saying why. Nothing is cut silently: `truncated` says when the list
 * was cut at the limit.
 */
export async function getTimeline(subjectId: string, query: TimelineQuery, signal?: AbortSignal) {
  return unwrap(
    await api.GET("/api/v1/subjects/{subject_id}/timeline", {
      params: {
        path: { subject_id: subjectId },
        query: {
          fact_type: query.factTypes.length > 0 ? [...query.factTypes] : undefined,
          verification_state: query.states.length > 0 ? [...query.states] : undefined,
          date_from: query.from || undefined,
          date_to: query.to || undefined,
          limit: TIMELINE_LIMIT,
        },
      },
      signal,
    }),
  );
}
