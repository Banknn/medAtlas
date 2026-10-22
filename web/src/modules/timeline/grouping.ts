import type { TimelineItem, UndatedReason } from "./api";

/** The year a dated fact is listed under: the year its period starts, or ends if only that is known. */
export function yearOf(item: TimelineItem): number {
  const temporal = "temporal" in item.fact ? item.fact.temporal : null;
  const date = temporal?.start ?? temporal?.end;
  return date ? Number.parseInt(date.value.slice(0, 4), 10) : 0;
}

/** Dated facts grouped by year, in the order given (which is time order). */
export function groupByYear(
  items: readonly TimelineItem[],
): { year: number; items: TimelineItem[] }[] {
  const groups: { year: number; items: TimelineItem[] }[] = [];
  for (const item of items) {
    const year = yearOf(item);
    const last = groups[groups.length - 1];
    if (last && last.year === year) last.items.push(item);
    else groups.push({ year, items: [item] });
  }
  return groups;
}

/** The reasons a fact can be off the line, in the order they are listed. */
export const UNDATED_REASONS: readonly UndatedReason[] = ["unresolved", "not_stated", "not_read"];

/** Facts with no place on the line, grouped by why, in the order they were found. Empty groups are left out. */
export function groupByReason(
  items: readonly TimelineItem[],
): { reason: UndatedReason; items: TimelineItem[] }[] {
  return UNDATED_REASONS.map((reason) => ({
    reason,
    items: items.filter((item) => item.placement.undated_reason === reason),
  })).filter((group) => group.items.length > 0);
}
