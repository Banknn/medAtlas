import { useTranslation } from "react-i18next";
import { formatPartialDate } from "@/core/format";
import type { TimelineItem } from "./api";
import { groupByReason, groupByYear } from "./grouping";
import { TimelineEntry } from "./TimelineEntry";
import styles from "./TimelineList.module.css";

/**
 * The facts in words, which is the way to read the timeline with a keyboard or a screen reader and
 * the full list the overview only summarises. Dated facts come first, from the earliest, under a
 * heading for each year; then the facts with no place on the line, in groups by why they have none.
 * The groups are different facts about the record (the document gives no time; it gives words that
 * could not be placed; this kind of fact is not read for a time) and are never merged.
 */
export function TimelineList({
  items,
  rangeChosen,
  activeId,
  onActivate,
}: {
  items: readonly TimelineItem[];
  /** A date range is set, which does not apply to the facts that have no date. */
  rangeChosen: boolean;
  activeId: string | undefined;
  onActivate: (id: string | undefined) => void;
}) {
  const { t } = useTranslation();
  const dated = items.filter((item) => item.placement.kind === "dated");
  const undated = items.filter((item) => item.placement.kind === "undated");
  const years = groupByYear(dated);
  const reasons = groupByReason(undated);

  return (
    <>
      {dated.length > 0 ? (
        <section aria-labelledby="timeline-list-heading" className={styles.section}>
          <h2 id="timeline-list-heading">{t("timeline.list.heading")}</h2>
          <p className={styles.intro}>{t("timeline.list.intro")}</p>
          {years.map((group) => (
            <div key={group.year}>
              <h3 className={styles.year}>
                {formatPartialDate({
                  value: String(group.year).padStart(4, "0"),
                  precision: "year",
                })}
              </h3>
              <ol className={styles.entries}>
                {group.items.map((item) => (
                  <TimelineEntry
                    key={item.fact.id}
                    item={item}
                    active={item.fact.id === activeId}
                    onActivate={onActivate}
                  />
                ))}
              </ol>
            </div>
          ))}
        </section>
      ) : null}

      {undated.length > 0 ? (
        <section aria-labelledby="timeline-undated-heading" className={styles.section}>
          <h2 id="timeline-undated-heading">{t("timeline.undated.heading")}</h2>
          <p className={styles.intro}>
            {t("timeline.undated.intro")}
            {rangeChosen ? ` ${t("timeline.undated.rangeNote")}` : ""}
          </p>
          {reasons.map((group) => (
            <div key={group.reason}>
              <h3 className={styles.reason}>{t(`timeline.undated.${group.reason}.heading`)}</h3>
              <p className={styles.intro}>{t(`timeline.undated.${group.reason}.description`)}</p>
              <ol className={styles.entries}>
                {group.items.map((item) => (
                  <TimelineEntry
                    key={item.fact.id}
                    item={item}
                    active={item.fact.id === activeId}
                    onActivate={onActivate}
                  />
                ))}
              </ol>
            </div>
          ))}
        </section>
      ) : null}
    </>
  );
}
