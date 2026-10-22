import { useTranslation } from "react-i18next";
import { formatDateTime } from "@/core/format";
import styles from "./HistoryList.module.css";
import { RevisionSummary } from "./RevisionSummary";
import type { Decision, Revision } from "./types";

/**
 * Everything that has happened to a fact: each decision (who, when, and the reason they gave) and,
 * once it has been corrected, each revision beside the others. Revision 1 is what the model found and
 * is never changed; a correction is a later revision written by a reviewer. Shared by the review
 * workspace and the provenance view, which fetch the same history in different ways.
 */
export function HistoryList({
  decisions,
  revisions,
  headingLevel = 4,
}: {
  decisions: readonly Decision[];
  revisions: readonly Revision[];
  /** The level of its two sub-headings, so they follow the heading of the section that holds it. */
  headingLevel?: 3 | 4;
}) {
  const { t } = useTranslation();
  const Subheading = `h${headingLevel}` as const;
  return (
    <>
      {decisions.length === 0 ? (
        <p className={styles.none}>{t("review.history.none")}</p>
      ) : (
        <>
          <Subheading className={styles.subheading}>{t("review.history.decisions")}</Subheading>
          <ol className={styles.list}>
            {decisions.map((decision) => (
              <li key={decision.id} className={styles.entry}>
                <p className={styles.line}>
                  {t("review.history.line", {
                    decision: t(`review.history.decision.${decision.decision}`),
                    reviewer: decision.reviewer_label,
                    when: formatDateTime(decision.decided_at),
                  })}
                </p>
                {decision.reason ? (
                  <p className={styles.reason} dir="auto">
                    <span className={styles.reasonLabel}>{t("review.history.reasonLabel")}: </span>
                    {decision.reason}
                  </p>
                ) : null}
              </li>
            ))}
          </ol>
        </>
      )}
      {revisions.length > 1 ? (
        <>
          <Subheading className={styles.subheading}>{t("review.history.revisions")}</Subheading>
          <ol className={styles.list}>
            {revisions.map((revision) => (
              <li key={revision.revision_number} className={styles.entry}>
                <p className={styles.line}>
                  {t("review.history.revision", { number: revision.revision_number })}
                  {", "}
                  {revision.written_by === "extraction"
                    ? t("review.history.byModel")
                    : t("review.history.byReviewer")}
                </p>
                <RevisionSummary content={revision.content} />
              </li>
            ))}
          </ol>
        </>
      ) : null}
    </>
  );
}
