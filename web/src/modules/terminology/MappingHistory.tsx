import { useTranslation } from "react-i18next";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { formatDateTime } from "@/core/format";
import { useMappingHistory } from "./hooks";
import styles from "./MappingHistory.module.css";

/**
 * Everything that has been decided about a mapping: each decision (who, when, and the reason they
 * gave), oldest first. A decision is never edited or removed; reopening adds a decision.
 */
export function MappingHistory({ mappingId }: { mappingId: string }) {
  const { t } = useTranslation();
  const history = useMappingHistory(mappingId, true);

  return (
    <section aria-labelledby="mapping-history-heading" className={styles.history}>
      <h3 id="mapping-history-heading" className={styles.heading}>
        {t("mappingReview.history.heading")}
      </h3>
      {history.isPending ? (
        <LoadingState label={t("mappingReview.history.loading")} />
      ) : history.isError ? (
        <ErrorState
          message={t("mappingReview.history.error")}
          onRetry={() => void history.refetch()}
        />
      ) : history.data.decisions.length === 0 ? (
        <p className={styles.none}>{t("mappingReview.history.none")}</p>
      ) : (
        <ol className={styles.list}>
          {history.data.decisions.map((decision) => (
            <li key={decision.id} className={styles.entry}>
              <p className={styles.line}>
                {t("mappingReview.history.line", {
                  decision: t(`mappingReview.history.decision.${decision.decision}`),
                  reviewer: decision.reviewer_label,
                  when: formatDateTime(decision.decided_at),
                })}
              </p>
              {decision.reason ? (
                <p className={styles.reason} dir="auto">
                  <span className={styles.reasonLabel}>
                    {t("mappingReview.history.reasonLabel")}:{" "}
                  </span>
                  {decision.reason}
                </p>
              ) : null}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
