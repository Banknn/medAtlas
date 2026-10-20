import { useTranslation } from "react-i18next";
import { distinctPlaces, supportingEvidence, timeEvidence } from "./evidence";
import styles from "./FactSource.module.css";
import { SourcePassage } from "./SourcePassage";
import type { Fact } from "./types";

/**
 * The paragraphs a fact points at, each with the cited words marked in place, and (for a time) the
 * paragraph where the time is stated, which may be a different one. The words are the document's
 * own, found by the backend; nothing here is the model's wording.
 */
export function FactSource({ fact }: { fact: Fact }) {
  const { t } = useTranslation();
  const places = distinctPlaces(supportingEvidence(fact));
  const timeSource = timeEvidence(fact);
  return (
    <>
      {places.map((evidence) => (
        <SourcePassage key={evidence.id} evidence={evidence} />
      ))}
      {timeSource ? (
        <div className={styles.timeSource}>
          <h4 className={styles.timeSourceHeading}>{t("facts.time.source")}</h4>
          <SourcePassage evidence={timeSource} />
        </div>
      ) : null}
    </>
  );
}
