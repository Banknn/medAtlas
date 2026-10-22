import type { FactType } from "@/components/fact/types";
import type { TimelineItem } from "./api";
import {
  type Domain,
  domainOf,
  type Mark,
  markOf,
  OPEN_END,
  packRows,
  spanOf,
  ticksFor,
} from "./geometry";

/** The kinds that can be drawn, in the order of their lanes. A condition is never dated. */
export const LANES: readonly FactType[] = [
  "event",
  "procedure",
  "medication_statement",
  "observation",
];

/** How many rows of marks one lane stacks before marks start to share a row. */
export const MAX_ROWS = 4;
/** The space kept between two marks in one row, in pixels. */
export const MARK_GAP = 4;

export interface DrawnMark {
  item: TimelineItem;
  mark: Mark;
  row: number;
}

export interface DrawnLane {
  type: FactType;
  marks: DrawnMark[];
  rows: number;
  /** How many dated facts of this kind there are, drawn or not (some may lie off the axis). */
  count: number;
}

export interface ChartModel {
  domain: Domain;
  lanes: DrawnLane[];
  ticks: ReturnType<typeof ticksFor>;
  /** Some mark shares a row with another because the lane ran out of rows. */
  crowded: boolean;
}

/** The days of a chosen range, as the API takes them (`YYYY-MM-DD`). */
function dayOfIso(iso: string): number | undefined {
  if (!iso) return undefined;
  const time = Date.parse(`${iso}T00:00:00Z`);
  return Number.isNaN(time) ? undefined : Math.round(time / 86_400_000);
}

/** Whether two marks in the same row overlap, which happens only when a lane ran out of rows. */
function someMarksOverlap(marks: readonly DrawnMark[]): boolean {
  const lastEnd = new Map<number, number>();
  for (const { mark, row } of marks) {
    // Marks arrive in order of their start, so only the latest end in a row can be overlapped.
    if ((lastEnd.get(row) ?? Number.NEGATIVE_INFINITY) > mark.x0) return true;
    lastEnd.set(row, Math.max(lastEnd.get(row) ?? Number.NEGATIVE_INFINITY, mark.x1));
  }
  return false;
}

/**
 * Everything the chart draws, worked out from the dated facts: the axis (the data, or the chosen
 * range exactly), a lane for each kind that has a dated fact, each fact's mark, and the row each mark
 * goes in. Null when there is nothing to draw. Pure, so it can be tested without a screen.
 */
export function chartModel(
  items: readonly TimelineItem[],
  width: number,
  range: { from: string; to: string },
): ChartModel | null {
  const dated = items.flatMap((item) => {
    const temporal = "temporal" in item.fact ? item.fact.temporal : null;
    const span = item.placement.kind === "dated" && temporal ? spanOf(temporal) : null;
    return span ? [{ item, span }] : [];
  });
  const domain = domainOf(
    dated.map((entry) => entry.span),
    { from: dayOfIso(range.from), to: dayOfIso(range.to) },
  );
  if (!domain || width <= 0) return null;

  let crowded = false;
  const lanes: DrawnLane[] = [];
  for (const type of LANES) {
    const own = dated.filter((entry) => entry.item.fact.fact_type === type);
    if (own.length === 0) continue;
    const drawn = own
      .map(({ item, span }) => ({ item, mark: markOf(span, domain, width) }))
      .filter((entry): entry is { item: TimelineItem; mark: Mark } => entry.mark !== null)
      .sort((a, b) => a.mark.x0 - b.mark.x0);
    // An open end is drawn past the period, so a neighbour must clear it too.
    const rows = packRows(
      drawn.map(({ mark }) => ({
        x0: mark.x0,
        x1: mark.x1 + (mark.openAfter ? OPEN_END : 0),
      })),
      MARK_GAP,
      MAX_ROWS,
    );
    const marks = drawn.map((entry, index) => ({ ...entry, row: rows[index] ?? 0 }));
    crowded ||= someMarksOverlap(marks);
    const usedRows = rows.length > 0 ? Math.max(...rows) + 1 : 1;
    lanes.push({
      type,
      count: own.length,
      rows: usedRows,
      marks,
    });
  }
  const maxTicks = Math.max(2, Math.floor(width / 96));
  return { domain, lanes, ticks: ticksFor(domain, maxTicks), crowded };
}
