import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ChevronIcon, InfoIcon } from "@/components/icons";
import { ProvenanceBadges } from "@/components/provenance/ProvenanceBadges";
import { formatDateTime } from "@/core/format";
import type { Fact, FactEvidence, MedicationFact, ObservationFact } from "./api";
import styles from "./FactItem.module.css";
import { SourcePassage } from "./SourcePassage";
import { TemporalLine } from "./TemporalLine";

/**
 * One fact: what kind it is, the condition, measurement, or medication statement in the document's
 * own words, what the document says about it (affirmed or negated, whose it is, when), its origin,
 * verification, and certainty, the words it came from, and (for an observation and a medication
 * statement) when. The evidence is always visible as a quote; the paragraph around it, where the time
 * is stated, and how the fact was found are one step away. Nothing here can change the fact: verifying
 * or correcting one is not possible yet.
 *
 * A medication statement is never presented as an order: it says so, and it shows the dose, route,
 * frequency, and status only as the document states them.
 */
export function FactItem({ fact }: { fact: Fact }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  // Evidence of two kinds: what supports the fact, and (for a time) where the time is stated.
  const supporting = fact.evidence.filter((evidence) => evidence.role === "supports");
  const [first] = supporting;
  // A fact is found at one or more places, and each place can be found by more than one extraction,
  // so the evidence is counted both ways: distinct places for what to read, distinct runs for how often.
  const places = distinctPlaces(supporting);
  const extractions = new Set(supporting.map((evidence) => evidence.processing_run_id)).size;
  const timeSource =
    fact.fact_type === "condition"
      ? undefined
      : fact.evidence.find(
          (evidence) =>
            evidence.role === "context" && evidence.id === fact.temporal.phrase_evidence_id,
        );
  const assertion = [
    t(`facts.assertion.${fact.polarity}`),
    t(`facts.assertion.${fact.experiencer}`),
    t(`facts.assertion.${fact.modality}`),
  ].join(" · ");
  const producer = fact.producer;

  return (
    <li className={styles.item}>
      <div className={styles.head}>
        <p className={styles.kind}>
          <span className="visually-hidden">{t("facts.type.label")}: </span>
          {t(`facts.type.${fact.fact_type}`)}
        </p>
        <FactHeading fact={fact} />
        <p className={styles.assertion}>
          <span className="visually-hidden">{t("facts.assertion.label")}: </span>
          {assertion}
        </p>
      </div>

      {fact.fact_type === "medication_statement" ? (
        <p className={styles.notice}>
          <InfoIcon width={14} height={14} className={styles.noticeIcon} />
          <span>
            <strong>{t("facts.medication.notAnOrder")}.</strong>{" "}
            {t("facts.medication.notAnOrderHint")}
          </span>
        </p>
      ) : null}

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
          {places.map((evidence) => (
            <SourcePassage key={evidence.id} evidence={evidence} />
          ))}
          {timeSource ? (
            <div className={styles.timeSource}>
              <h4 className={styles.timeSourceHeading}>{t("facts.time.source")}</h4>
              <SourcePassage evidence={timeSource} />
            </div>
          ) : null}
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

/** The part of a fact that differs by kind: what it is about, in the document's own words. */
function FactHeading({ fact }: { fact: Fact }) {
  if (fact.fact_type === "observation") return <ObservationHeading fact={fact} />;
  if (fact.fact_type === "medication_statement") return <MedicationHeading fact={fact} />;
  return (
    <p className={styles.condition} dir="auto">
      {fact.condition_text}
    </p>
  );
}

function ObservationHeading({ fact }: { fact: ObservationFact }) {
  const { t } = useTranslation();
  return (
    <>
      <p className={styles.condition} dir="auto">
        {fact.name}
      </p>
      <p className={styles.value} dir="auto">
        <span className="visually-hidden">{t("facts.observation.value")}: </span>
        <span>{fact.value_text}</span>
        {fact.unit ? (
          <>
            {" "}
            <span className="visually-hidden">{t("facts.observation.unit")}: </span>
            <span>{fact.unit}</span>
          </>
        ) : null}
      </p>
      {fact.reference_range || fact.flag ? (
        <dl className={styles.stated}>
          {fact.reference_range ? (
            <div>
              <dt>{t("facts.observation.range")}</dt>
              <dd dir="auto">{fact.reference_range}</dd>
            </div>
          ) : null}
          {fact.flag ? (
            <div>
              <dt>{t("facts.observation.flag")}</dt>
              <dd dir="auto">{fact.flag}</dd>
            </div>
          ) : null}
        </dl>
      ) : null}
    </>
  );
}

function MedicationHeading({ fact }: { fact: MedicationFact }) {
  const { t } = useTranslation();
  return (
    <>
      <p className={styles.condition} dir="auto">
        {fact.substance}
      </p>
      <dl className={styles.stated}>
        {fact.dose ? (
          <div>
            <dt>{t("facts.medication.dose")}</dt>
            <dd dir="auto">{fact.dose}</dd>
          </div>
        ) : null}
        {fact.route ? (
          <div>
            <dt>{t("facts.medication.route")}</dt>
            <dd dir="auto">{fact.route}</dd>
          </div>
        ) : null}
        {fact.frequency ? (
          <div>
            <dt>{t("facts.medication.frequency")}</dt>
            <dd dir="auto">{fact.frequency}</dd>
          </div>
        ) : null}
        <div>
          <dt>{t("facts.medication.status")}</dt>
          <dd dir="auto">
            {fact.status && fact.status_text
              ? t("facts.medication.statusValue", {
                  status: t(`facts.status.${fact.status}`),
                  words: fact.status_text,
                })
              : t("facts.medication.statusNone")}
          </dd>
        </div>
      </dl>
    </>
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
