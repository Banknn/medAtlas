import { useTranslation } from "react-i18next";
import { DashedCircleIcon, InfoIcon } from "@/components/icons";
import { formatPartialDate } from "@/core/format";
import styles from "./TemporalLine.module.css";
import type { Temporal } from "./types";

/**
 * When an observation or a medication statement is said to be true, and how that was worked out.
 *
 * Four situations are different and are never merged: the document gives no time ("not stated"), it
 * gives words MedAtlas could not turn into a date (shown as the words), it gives a date (shown to the
 * precision it has, never a made-up day), or it gives a relative time that was worked out from the
 * document date recorded at upload (shown with the words and that date). Doubt the document itself
 * expresses about a time is shown too. Meaning is always words, never colour alone.
 */
export function TemporalLine({ temporal }: { temporal: Temporal }) {
  const { t } = useTranslation();
  const placed = temporal.basis === "stated_date" || temporal.basis === "relative_to_document_date";
  const { start, end } = temporal;

  /** The dates the time covers, to the precision it has: one period, a span, or "from" with no end. */
  function when(): string {
    if (start && end) {
      return start.value === end.value && start.precision === end.precision
        ? formatPartialDate(start)
        : t("facts.time.range", { start: formatPartialDate(start), end: formatPartialDate(end) });
    }
    if (start) return t("facts.time.since", { start: formatPartialDate(start) });
    if (end) return t("facts.time.until", { end: formatPartialDate(end) });
    return "";
  }

  return (
    <div className={styles.time}>
      <p className={styles.main}>
        <span className={styles.label}>{t("facts.time.label")}: </span>
        {temporal.basis === "not_stated" ? (
          <span className={styles.muted}>
            <DashedCircleIcon width={14} height={14} className={styles.icon} />
            {t("facts.time.notStated")}
          </span>
        ) : temporal.basis === "unresolved" ? (
          <span className={styles.muted} dir="auto">
            <DashedCircleIcon width={14} height={14} className={styles.icon} />
            {t("facts.time.unresolved", { phrase: temporal.phrase })}
          </span>
        ) : (
          <span className={styles.when}>{when()}</span>
        )}
      </p>

      {temporal.basis === "stated_date" ? (
        <p className={styles.note} dir="auto">
          {t("facts.time.asWritten", { phrase: temporal.phrase })}
        </p>
      ) : null}
      {temporal.basis === "relative_to_document_date" && temporal.anchor ? (
        <p className={styles.note} dir="auto">
          {t("facts.time.workedOut", {
            phrase: temporal.phrase,
            anchor: formatPartialDate(temporal.anchor),
          })}
        </p>
      ) : null}
      {placed && temporal.certainty !== "stated" ? (
        <p className={styles.note}>
          <InfoIcon width={14} height={14} className={styles.icon} />
          {temporal.certainty === "hedged" ? t("facts.time.hedged") : t("facts.time.unclear")}
        </p>
      ) : null}
    </div>
  );
}
