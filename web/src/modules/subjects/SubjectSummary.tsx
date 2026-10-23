import { useTranslation } from "react-i18next";
import { SyntheticMarker } from "@/components/SyntheticMarker";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { ProblemError } from "@/core/api/problem";
import { formatDateTime, formatPartialDate } from "@/core/format";
import { useSubject } from "./hooks";
import styles from "./SubjectSummary.module.css";

/** One subject and its recorded demographics. Demographics are shown as recorded, not as facts. */
export function SubjectSummary({ subjectId }: { subjectId: string }) {
  const { t } = useTranslation();
  const subject = useSubject(subjectId);

  if (subject.isPending) return <LoadingState label={t("subjects.loading")} />;
  if (subject.isError) {
    if (subject.error instanceof ProblemError && subject.error.status === 404) {
      return (
        <EmptyState
          title={t("subjects.detail.notFound.title")}
          description={t("subjects.detail.notFound.description")}
        />
      );
    }
    return (
      <ErrorState
        title={t("subjects.loadError.title")}
        message={t("subjects.loadError.message")}
        onRetry={() => void subject.refetch()}
      />
    );
  }

  const data = subject.data;
  return (
    <section aria-labelledby="demographics" className={styles.summary}>
      <SyntheticMarker>{t("subjects.detail.synthetic")}</SyntheticMarker>
      {data.purpose === "evaluation" ? (
        <p className={styles.note}>{t("subjects.detail.evaluationNote")}</p>
      ) : null}
      <h2 id="demographics">{t("subjects.detail.demographics")}</h2>
      <p className={styles.note}>{t("subjects.detail.demographicsNote")}</p>
      <dl className={styles.facts}>
        <div>
          <dt>{t("subjects.columns.recordedSex")}</dt>
          <dd>
            {data.recorded_sex ? t(`subjects.sex.${data.recorded_sex}`) : t("common.notRecorded")}
          </dd>
        </div>
        <div>
          <dt>{t("subjects.columns.birthDate")}</dt>
          <dd>{data.birth_date ? formatPartialDate(data.birth_date) : t("common.notRecorded")}</dd>
        </div>
        <div>
          <dt>{t("subjects.columns.created")}</dt>
          <dd>
            <time dateTime={data.created_at}>{formatDateTime(data.created_at)}</time>
          </dd>
        </div>
      </dl>
    </section>
  );
}
