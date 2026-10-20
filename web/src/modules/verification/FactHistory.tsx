import { useTranslation } from "react-i18next";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { formatDateTime } from "@/core/format";
import styles from "./FactHistory.module.css";
import { useFactHistory } from "./hooks";
import { RevisionSummary } from "./RevisionSummary";

/**
 * Everything that has happened to a fact: each decision (who, when, and the reason they gave) and,
 * once it has been corrected, each revision beside the others. Revision 1 is what the model found and
 * is never changed; a correction is a later revision written by a reviewer.
 */
export function FactHistory({ factId }: { factId: string }) {
  const { t } = useTranslation();
  const history = useFactHistory(factId, true);

  return (
    <section aria-labelledby="history-heading" className={styles.history}>
      <h3 id="history-heading" className={styles.heading}>
        {t("review.history.heading")}
      </h3>
      {history.isPending ? (
        <LoadingState label={t("review.history.loading")} />
      ) : history.isError ? (
        <ErrorState message={t("review.history.error")} onRetry={() => void history.refetch()} />
      ) : (
        <>
          {history.data.decisions.length === 0 ? (
            <p className={styles.none}>{t("review.history.none")}</p>
          ) : (
            <>
              <h4 className={styles.subheading}>{t("review.history.decisions")}</h4>
              <ol className={styles.list}>
                {history.data.decisions.map((decision) => (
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
                        <span className={styles.reasonLabel}>
                          {t("review.history.reasonLabel")}:{" "}
                        </span>
                        {decision.reason}
                      </p>
                    ) : null}
                  </li>
                ))}
              </ol>
            </>
          )}
          {history.data.revisions.length > 1 ? (
            <>
              <h4 className={styles.subheading}>{t("review.history.revisions")}</h4>
              <ol className={styles.list}>
                {history.data.revisions.map((revision) => (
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
      )}
    </section>
  );
}
