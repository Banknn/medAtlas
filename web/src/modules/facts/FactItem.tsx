import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ChevronIcon } from "@/components/icons";
import { ProvenanceBadges } from "@/components/provenance/ProvenanceBadges";
import { formatDateTime } from "@/core/format";
import type { Fact, FactEvidence } from "./api";
import styles from "./FactItem.module.css";
import { SourcePassage } from "./SourcePassage";

/**
 * One fact: the condition as the document words it, what the document says about it (affirmed or
 * negated, whose it is, when), its origin, verification, and certainty, and the words it came from.
 * The evidence is always visible as a quote; the paragraph around it, and how the fact was found,
 * are one step away. Nothing here can change the fact: verifying or correcting one is not possible
 * yet.
 */
export function FactItem({ fact }: { fact: Fact }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [first] = fact.evidence;
  // A fact is found at one or more places, and each place can be found by more than one extraction,
  // so the evidence is counted both ways: distinct places for what to read, distinct runs for how often.
  const places = distinctPlaces(fact.evidence);
  const extractions = new Set(fact.evidence.map((evidence) => evidence.processing_run_id)).size;
  const assertion = [
    t(`facts.assertion.${fact.polarity}`),
    t(`facts.assertion.${fact.experiencer}`),
    t(`facts.assertion.${fact.modality}`),
  ].join(" · ");
  const producer = fact.producer;

  return (
    <li className={styles.item}>
      <div className={styles.head}>
        <p className={styles.condition} dir="auto">
          {fact.condition_text}
        </p>
        <p className={styles.assertion}>
          <span className="visually-hidden">{t("facts.assertion.label")}: </span>
          {assertion}
        </p>
      </div>

      <ProvenanceBadges
        origin={fact.origin}
        verification={fact.verification_state}
        certainty={fact.certainty}
      />

      {first ? (
        <p className={styles.quote} dir="auto">
          <span className={styles.quoteLabel}>{t("facts.fromDocument")}: </span>
          <q>{first.quote}</q>
        </p>
      ) : null}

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
          {places.map((evidence) => (
            <SourcePassage key={evidence.id} evidence={evidence} />
          ))}
          <dl className={styles.details}>
            <div>
              <dt>{t("facts.method")}</dt>
              <dd>
                <code>
                  {producer.component_name} {producer.component_version}
                </code>
              </dd>
            </div>
            {producer.provider && producer.model ? (
              <div>
                <dt>{t("extraction.model")}</dt>
                <dd>
                  <code>
                    {producer.provider} · {producer.model}
                  </code>
                </dd>
              </div>
            ) : null}
            {producer.finished_at ? (
              <div>
                <dt>{t("facts.extractedAt")}</dt>
                <dd>
                  <time dateTime={producer.finished_at}>
                    {formatDateTime(producer.finished_at)}
                  </time>
                </dd>
              </div>
            ) : null}
            {places.length > 1 ? (
              <div>
                <dt className="visually-hidden">{t("facts.detailsHeading")}</dt>
                <dd>{t("facts.foundIn", { count: places.length })}</dd>
              </div>
            ) : null}
            {extractions > 1 ? (
              <div>
                <dt className="visually-hidden">{t("facts.detailsHeading")}</dt>
                <dd>{t("facts.foundBy", { count: extractions })}</dd>
              </div>
            ) : null}
          </dl>
          <ul className={styles.legend}>
            <li>{t(`provenance.legend.${fact.origin}`)}</li>
            <li>{t(`provenance.legend.${fact.verification_state}`)}</li>
            <li>{t(`provenance.legend.${fact.certainty}`)}</li>
          </ul>
        </div>
      </details>
    </li>
  );
}

/** The distinct places a fact was found, in the order they were first recorded. */
function distinctPlaces(evidence: readonly FactEvidence[]): FactEvidence[] {
  const seen = new Set<string>();
  return evidence.filter((item) => {
    const place = `${item.segment_id}:${item.start_offset}:${item.end_offset}`;
    if (seen.has(place)) return false;
    seen.add(place);
    return true;
  });
}
