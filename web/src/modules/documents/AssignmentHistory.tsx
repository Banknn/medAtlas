import { useTranslation } from "react-i18next";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { formatDateTime } from "@/core/format";
import styles from "./AssignmentHistory.module.css";
import { useAssignments } from "./hooks";

/**
 * Who a document was assigned to, in order, with the reason for each change. It is a timeline because
 * it really is a sequence of events. Entries are never edited.
 */
export function AssignmentHistory({ documentId }: { documentId: string }) {
  const { t } = useTranslation();
  const assignments = useAssignments(documentId);

  if (assignments.isPending) return <LoadingState label={t("documents.history.loading")} />;
  if (assignments.isError) {
    return (
      <ErrorState
        message={t("documents.history.error")}
        onRetry={() => void assignments.refetch()}
      />
    );
  }
  if (assignments.data.length === 0) return <p>{t("documents.history.empty")}</p>;

  return (
    <ol className={styles.timeline} aria-label={t("documents.history.caption")}>
      {assignments.data.map((entry) => {
        const to = entry.subject_display_label ?? entry.subject_id;
        const from = entry.previous_subject_display_label ?? entry.previous_subject_id ?? "";
        return (
          <li key={entry.id} className={styles.entry}>
            <p className={styles.what}>
              {entry.action === "assign"
                ? t("documents.history.assignedTo", { subject: to })
                : t("documents.history.reassigned", { from, to })}
            </p>
            <time className={styles.when} dateTime={entry.assigned_at}>
              {formatDateTime(entry.assigned_at)}
            </time>
            {entry.reason ? (
              <p className={styles.reason}>
                <span className="visually-hidden">{t("documents.history.reasonLabel")}: </span>
                {entry.reason}
              </p>
            ) : null}
          </li>
        );
      })}
    </ol>
  );
}
