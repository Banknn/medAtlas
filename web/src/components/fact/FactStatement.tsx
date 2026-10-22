import { useTranslation } from "react-i18next";
import { InfoIcon } from "../icons";
import styles from "./FactStatement.module.css";
import type { Fact, MedicationFact, ObservationFact } from "./types";

/**
 * What a fact says, in the document's own words: what kind it is, the condition, measurement,
 * medication statement, procedure, or event, and what the document says about it (affirmed or
 * negated, whose it is, when). A medication statement is never presented as an order: it says so,
 * and it shows the dose, route, frequency, and status only as the document states them. A procedure
 * the document says is planned says the same. Shared by every screen that shows a fact, so the same
 * fact is worded the same way wherever it appears.
 */
export function FactStatement({ fact }: { fact: Fact }) {
  const { t } = useTranslation();
  const assertion = [
    t(`facts.assertion.${fact.polarity}`),
    t(`facts.assertion.${fact.experiencer}`),
    t(`facts.assertion.${fact.modality}`),
  ].join(" · ");
  return (
    <>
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
      {fact.fact_type === "procedure" && fact.modality === "planned" ? (
        <p className={styles.notice}>
          <InfoIcon width={14} height={14} className={styles.noticeIcon} />
          <span>
            <strong>{t("facts.procedure.notAnOrder")}.</strong>{" "}
            {t("facts.procedure.notAnOrderHint")}
          </span>
        </p>
      ) : null}
    </>
  );
}

/** The part of a fact that differs by kind: what it is about, in the document's own words. */
function FactHeading({ fact }: { fact: Fact }) {
  if (fact.fact_type === "observation") return <ObservationHeading fact={fact} />;
  if (fact.fact_type === "medication_statement") return <MedicationHeading fact={fact} />;
  if (fact.fact_type === "procedure" || fact.fact_type === "event") {
    return (
      <p className={styles.condition} dir="auto">
        {fact.fact_type === "procedure" ? fact.procedure_text : fact.event_text}
      </p>
    );
  }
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
