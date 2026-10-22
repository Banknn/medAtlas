import { useTranslation } from "react-i18next";
import { SourcePassage } from "@/components/fact/SourcePassage";
import type { Fact, FactEvidence } from "@/components/fact/types";
import { formatNumber } from "@/core/format";
import type { ProvenanceRun } from "./api";
import styles from "./EvidenceList.module.css";

/** The evidence that supports a fact comes before the evidence of where its time is stated. */
const ROLE_ORDER: Record<FactEvidence["role"], number> = { supports: 0, context: 1 };

/**
 * Every piece of evidence of a fact with its role, the passage it is in with the cited words marked,
 * where in the passage they are, and the extraction that found it. The words are the document's own:
 * the application located each one by searching, and the model never gave a position.
 */
export function EvidenceList({ fact, runs }: { fact: Fact; runs: readonly ProvenanceRun[] }) {
  const { t } = useTranslation();
  const ordered = [...fact.evidence].sort((a, b) => ROLE_ORDER[a.role] - ROLE_ORDER[b.role]);
  const runNumber = (evidence: FactEvidence) =>
    runs.findIndex((run) => run.run_id === evidence.processing_run_id) + 1;

  return (
    <ol className={styles.list}>
      {ordered.map((evidence) => (
        <li key={evidence.id} id={`evidence-${evidence.id}`} className={styles.item}>
          <p className={styles.role}>{t(`explorer.evidence.role.${evidence.role}`)}</p>
          <SourcePassage evidence={evidence} />
          <p className={styles.meta}>
            {t("explorer.evidence.characters", {
              from: formatNumber(evidence.start_offset + 1),
              to: formatNumber(evidence.end_offset),
            })}
          </p>
          <p className={styles.meta}>
            {t("explorer.evidence.foundBy")}:{" "}
            <a href={`#run-${evidence.processing_run_id}`}>
              {t("explorer.evidence.run", { number: runNumber(evidence) })}
            </a>
          </p>
        </li>
      ))}
    </ol>
  );
}
