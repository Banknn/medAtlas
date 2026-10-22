import { useTranslation } from "react-i18next";
import styles from "./RevisionSummary.module.css";
import type { Revision } from "./types";

/**
 * What one revision of a fact says, field by field, in the stated words. Used in the history to put
 * the model's original beside a reviewer's correction. Nothing is converted or completed. Shared by the
 * review workspace and the provenance view, which both show a fact's history.
 */
export function RevisionSummary({ content }: { content: Revision["content"] }) {
  const { t } = useTranslation();
  const rows: [string, string][] = [];
  if (content.fact_type === "condition") {
    rows.push([t("review.correction.condition"), content.condition_text]);
  } else if (content.fact_type === "observation") {
    rows.push([t("review.correction.name"), content.name]);
    rows.push([t("review.correction.value"), content.value_text]);
    if (content.unit) rows.push([t("review.correction.unit"), content.unit]);
    if (content.reference_range) rows.push([t("review.correction.range"), content.reference_range]);
    if (content.flag) rows.push([t("review.correction.flag"), content.flag]);
  } else if (content.fact_type === "procedure") {
    rows.push([t("review.correction.procedure"), content.procedure_text]);
  } else if (content.fact_type === "event") {
    rows.push([t("review.correction.event"), content.event_text]);
  } else {
    rows.push([t("review.correction.substance"), content.substance]);
    if (content.dose) rows.push([t("review.correction.dose"), content.dose]);
    if (content.route) rows.push([t("review.correction.route"), content.route]);
    if (content.frequency) rows.push([t("review.correction.frequency"), content.frequency]);
    rows.push([
      t("review.correction.status"),
      content.status && content.status_text
        ? t("facts.medication.statusValue", {
            status: t(`facts.status.${content.status}`),
            words: content.status_text,
          })
        : t("review.correction.statusNone"),
    ]);
  }
  rows.push([
    t("facts.assertion.label"),
    [
      t(`facts.assertion.${content.polarity}`),
      t(`facts.assertion.${content.experiencer}`),
      t(`facts.assertion.${content.modality}`),
      t(`provenance.certainty.${content.certainty}`),
    ].join(" · "),
  ]);
  return (
    <dl className={styles.rows}>
      {rows.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd dir="auto">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
