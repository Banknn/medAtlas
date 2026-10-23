import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button } from "@/components/Button";
import { RecordCell, RecordList, RecordRow } from "@/components/RecordList";
import { StatusIndicator } from "@/components/StatusIndicator";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { formatDateTimeShort } from "@/core/format";
import type { SyntheticBatch } from "./api";
import styles from "./BatchList.module.css";
import { useBatches } from "./hooks";

function Settings({ batch }: { batch: SyntheticBatch }) {
  const { t } = useTranslation();
  if (batch.source !== "generated") return <>{t("synthetic.source.hand_authored")}</>;
  return (
    <>
      {t("synthetic.settings", {
        seed: batch.seed,
        noise: batch.noise_level,
        documents: batch.documents_per_subject,
      })}
    </>
  );
}

function Made({ batch }: { batch: SyntheticBatch }) {
  const { t } = useTranslation();
  const counts =
    batch.subject_count != null && batch.documents_per_subject != null
      ? t("synthetic.counts.of", {
          subjects: batch.subjects,
          expectedSubjects: batch.subject_count,
          documents: batch.documents,
          expectedDocuments: batch.subject_count * batch.documents_per_subject,
        })
      : t("synthetic.counts.plain", { subjects: batch.subjects, documents: batch.documents });
  return (
    <>
      {counts}{" "}
      <StatusIndicator tone={batch.complete ? "positive" : "critical"}>
        {batch.complete ? t("synthetic.complete") : t("synthetic.incomplete")}
      </StatusIndicator>
    </>
  );
}

/** Batches, newest first. A batch that did not finish says so, and how to finish it. */
export function BatchList() {
  const { t } = useTranslation();
  const batches = useBatches();

  if (batches.isPending) return <LoadingState label={t("synthetic.loading")} />;
  if (batches.isError) {
    return (
      <ErrorState
        title={t("synthetic.loadError.title")}
        message={t("synthetic.loadError.message")}
        onRetry={() => void batches.refetch()}
      />
    );
  }

  const items = batches.data.pages.flatMap((page) => page.items);
  if (items.length === 0) {
    return (
      <EmptyState
        title={t("synthetic.empty.title")}
        description={t("synthetic.empty.description")}
      />
    );
  }

  return (
    <div>
      <RecordList
        label={t("synthetic.caption")}
        columns={[
          t("synthetic.columns.batch"),
          t("synthetic.columns.settings"),
          t("synthetic.columns.made"),
          t("synthetic.columns.created"),
        ]}
        template="minmax(0, 1.8fr) minmax(0, 1.4fr) minmax(0, 1.6fr) minmax(9rem, 1fr)"
      >
        {items.map((batch) => (
          <RecordRow
            key={batch.id}
            primary={
              <span className={styles.name}>
                <span className={styles.label}>{batch.label}</span>
                <span>{t(`synthetic.purpose.${batch.purpose}`)}</span>
                <Link to={`/subjects?batch=${batch.id}`}>{t("synthetic.viewSubjects")}</Link>
              </span>
            }
          >
            <RecordCell label={t("synthetic.columns.settings")}>
              <Settings batch={batch} />
            </RecordCell>
            <RecordCell label={t("synthetic.columns.made")}>
              <Made batch={batch} />
            </RecordCell>
            <RecordCell label={t("synthetic.columns.created")}>
              <time dateTime={batch.created_at}>{formatDateTimeShort(batch.created_at)}</time>
            </RecordCell>
          </RecordRow>
        ))}
      </RecordList>
      {batches.hasNextPage ? (
        <Button
          onClick={() => void batches.fetchNextPage()}
          disabled={batches.isFetchingNextPage}
          className={styles.more}
        >
          {batches.isFetchingNextPage ? t("common.loadingMore") : t("common.loadMore")}
        </Button>
      ) : null}
    </div>
  );
}
