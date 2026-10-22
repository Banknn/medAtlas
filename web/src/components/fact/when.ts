import type { TFunction } from "i18next";
import { formatPartialDate } from "@/core/format";
import type { Temporal } from "./types";

/**
 * The dates a time covers, in words and to the precision it has: one period ("March 2021", "1989"),
 * a span ("4 to 10 March 2024"), a start with no end stated, or an end with no start. A year is shown
 * as a year, never as a made-up day. Empty when the time places no date (the document gave none, or
 * gave words that could not be placed). Shared by every screen that says when a fact is said to be.
 */
export function whenText(temporal: Temporal, t: TFunction): string {
  const { start, end } = temporal;
  if (start && end) {
    return start.value === end.value && start.precision === end.precision
      ? formatPartialDate(start)
      : t("facts.time.range", { start: formatPartialDate(start), end: formatPartialDate(end) });
  }
  if (start) return t("facts.time.since", { start: formatPartialDate(start) });
  if (end) return t("facts.time.until", { end: formatPartialDate(end) });
  return "";
}
