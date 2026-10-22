import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { formatDateTime } from "@/core/format";
import { distinctPlaces, supportingEvidence } from "./evidence";
import styles from "./FactProvenance.module.css";
import type { Fact } from "./types";

/**
 * How a fact was found (the method, the prompt when the screen has it, the model, when) and what
 * each of its three labels means. A fact found at several places, or by several extractions, says
 * so. Shared so every screen explains a fact's origin, verification, and certainty in the same
 * words. The prompt is the producing run's, by name and version; it is a different thing from the
 * method (the pipeline component) and from the model, and is shown on its own line, only when the
 * screen was given one (the review screen is).
 */
export function FactProvenance({
  fact,
  prompt,
}: {
  fact: Fact;
  prompt?: { name: string; version: number };
}) {
  const { t } = useTranslation();
  const producer = fact.producer;
  const supporting = supportingEvidence(fact);
  const places = distinctPlaces(supporting).length;
  const extractions = new Set(supporting.map((evidence) => evidence.processing_run_id)).size;
  return (
    <>
      <dl className={styles.details}>
        <div>
          <dt>{t("facts.method")}</dt>
          <dd>
            <code>
              {producer.component_name} {producer.component_version}
            </code>
          </dd>
        </div>
        {prompt ? (
          <div>
            <dt>{t("facts.prompt")}</dt>
            <dd>
              <code>{t("facts.promptValue", { name: prompt.name, version: prompt.version })}</code>
            </dd>
          </div>
        ) : null}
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
              <time dateTime={producer.finished_at}>{formatDateTime(producer.finished_at)}</time>
            </dd>
          </div>
        ) : null}
        {places > 1 ? (
          <div>
            <dt className="visually-hidden">{t("facts.detailsHeading")}</dt>
            <dd>{t("facts.foundIn", { count: places })}</dd>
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
      <p className={styles.full}>
        <Link to={`/facts/${fact.id}/provenance`}>{t("facts.fullProvenance")}</Link>
      </p>
    </>
  );
}
