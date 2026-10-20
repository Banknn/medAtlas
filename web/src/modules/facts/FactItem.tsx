import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { supportingEvidence } from "@/components/fact/evidence";
import { FactProvenance } from "@/components/fact/FactProvenance";
import { FactSource } from "@/components/fact/FactSource";
import { FactStatement } from "@/components/fact/FactStatement";
import { TemporalLine } from "@/components/fact/TemporalLine";
import type { Fact } from "@/components/fact/types";
import { ChevronIcon } from "@/components/icons";
import { ProvenanceBadges } from "@/components/provenance/ProvenanceBadges";
import styles from "./FactItem.module.css";

/**
 * One fact: what kind it is, the condition, measurement, or medication statement in the document's
 * own words, what the document says about it (affirmed or negated, whose it is, when), its origin,
 * verification, and certainty, the words it came from, and (for an observation and a medication
 * statement) when. The evidence is always visible as a quote; the paragraph around it, where the time
 * is stated, and how the fact was found are one step away. Nothing here changes the fact: a fact is
 * verified, corrected, or rejected in the review workspace, and the link below goes there.
 *
 * A medication statement is never presented as an order: it says so, and it shows the dose, route,
 * frequency, and status only as the document states them.
 */
export function FactItem({ fact }: { fact: Fact }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [first] = supportingEvidence(fact);

  return (
    <li className={styles.item}>
      <FactStatement fact={fact} />

      <ProvenanceBadges
        origin={fact.origin}
        verification={fact.verification_state}
        certainty={fact.certainty}
      />

      {fact.revision_number > 1 ? (
        <p className={styles.corrected}>
          {t("facts.revision", { number: fact.revision_number })}. {t("facts.correctedNote")}
        </p>
      ) : null}

      {first ? (
        <p className={styles.quote} dir="auto">
          <span className={styles.quoteLabel}>{t("facts.fromDocument")}: </span>
          <q>{first.quote}</q>
        </p>
      ) : null}

      {fact.fact_type !== "condition" ? <TemporalLine temporal={fact.temporal} /> : null}

      <details
        className={styles.more}
        open={open}
        onToggle={(event) => setOpen(event.currentTarget.open)}
      >
        <summary className={styles.summary}>
          <ChevronIcon width={14} height={14} className={styles.chevron} />
          {open ? t("facts.hideSource") : t("facts.viewSource")}
        </summary>
        <div className={styles.body}>
          <FactSource fact={fact} />
          <FactProvenance fact={fact} />
        </div>
      </details>

      <Link
        className={styles.review}
        to={`/review?fact=${fact.id}&state=${fact.verification_state}`}
      >
        {t("facts.reviewLink")}
      </Link>
    </li>
  );
}
