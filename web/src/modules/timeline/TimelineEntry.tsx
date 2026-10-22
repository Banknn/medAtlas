import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { FactProvenance } from "@/components/fact/FactProvenance";
import { FactSource } from "@/components/fact/FactSource";
import { FactStatement } from "@/components/fact/FactStatement";
import { TemporalLine } from "@/components/fact/TemporalLine";
import { whenText } from "@/components/fact/when";
import { ChevronIcon } from "@/components/icons";
import { ProvenanceBadges } from "@/components/provenance/ProvenanceBadges";
import { formatPartialDate } from "@/core/format";
import type { TimelineItem } from "./api";
import styles from "./TimelineEntry.module.css";

/** The id the list entry of a fact has, so a mark in the overview can go to it. */
export const entryId = (factId: string) => `timeline-fact-${factId}`;

/**
 * One fact on the timeline: when (to the precision it has), what it says in the document's own words
 * with its kind and what the document says about it, whether anyone has checked it, and the words it
 * came from one step away. A fact that has no place on the line says what its time is instead: the
 * words the document gave, as written. Nothing here changes a fact; the link goes to the review.
 *
 * The entry is a stop for the keyboard and a target for the overview: pointing at it or moving focus
 * into it lights its mark there, and pressing the mark moves focus here.
 */
export function TimelineEntry({
  item,
  active,
  onActivate,
}: {
  item: TimelineItem;
  active: boolean;
  onActivate: (id: string | undefined) => void;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const { fact, document } = item;
  const temporal = "temporal" in fact ? fact.temporal : null;

  return (
    <li
      id={entryId(fact.id)}
      tabIndex={-1}
      className={styles.entry}
      data-active={active ? "true" : undefined}
      onPointerEnter={() => onActivate(fact.id)}
      onPointerLeave={() => onActivate(undefined)}
      onFocus={() => onActivate(fact.id)}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) onActivate(undefined);
      }}
    >
      <div className={styles.when}>
        <span className="visually-hidden">{t("timeline.entry.when")}: </span>
        {item.placement.kind === "dated" && temporal ? (
          <>
            <span className={styles.date}>{whenText(temporal, t)}</span>
            {temporal.basis === "relative_to_document_date" && temporal.anchor ? (
              <span className={styles.note} dir="auto">
                {t("facts.time.workedOut", {
                  phrase: temporal.phrase,
                  anchor: formatPartialDate(temporal.anchor),
                })}
              </span>
            ) : null}
            {temporal.certainty !== "stated" ? (
              <span className={styles.note}>
                {temporal.certainty === "hedged" ? t("facts.time.hedged") : t("facts.time.unclear")}
              </span>
            ) : null}
          </>
        ) : temporal?.basis === "unresolved" ? (
          <span className={styles.words} dir="auto">
            {t("timeline.entry.asWritten", { phrase: temporal.phrase })}
          </span>
        ) : null}
      </div>

      <div className={styles.body}>
        <FactStatement fact={fact} />
        <ProvenanceBadges
          origin={fact.origin}
          verification={fact.verification_state}
          certainty={fact.certainty}
        />
        <details
          className={styles.more}
          open={open}
          onToggle={(event) => setOpen(event.currentTarget.open)}
        >
          <summary className={styles.summary}>
            <ChevronIcon width={14} height={14} className={styles.chevron} />
            {open ? t("facts.hideSource") : t("facts.viewSource")}
          </summary>
          <div className={styles.details}>
            <FactSource fact={fact} />
            {temporal ? <TemporalLine temporal={temporal} /> : null}
            <FactProvenance fact={fact} />
          </div>
        </details>

        <p className={styles.links}>
          <Link to={`/documents/${document.document_id}/versions/${document.version_id}`}>
            {t("timeline.entry.openDocument")}
          </Link>
          <span className={styles.file} dir="auto">
            {t("timeline.entry.from", { file: document.file_name })}
          </span>
          <Link to={`/review?fact=${fact.id}&state=${fact.verification_state}`}>
            {t("facts.reviewLink")}
          </Link>
        </p>
      </div>
    </li>
  );
}
