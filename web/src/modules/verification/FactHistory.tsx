import { useTranslation } from "react-i18next";
import { HistoryList } from "@/components/fact/HistoryList";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import styles from "./FactHistory.module.css";
import { useFactHistory } from "./hooks";

/**
 * Everything that has happened to a fact: each decision (who, when, and the reason they gave) and,
 * once it has been corrected, each revision beside the others. This fetches the history; the list
 * itself is shared with the provenance view.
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
        <HistoryList decisions={history.data.decisions} revisions={history.data.revisions} />
      )}
    </section>
  );
}
