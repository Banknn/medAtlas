import { useTranslation } from "react-i18next";
import { useParams } from "react-router";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { ProblemError } from "@/core/api/problem";
import { useSubject } from "@/modules/subjects/hooks";
import { Timeline } from "@/modules/timeline/Timeline";
import styles from "./pages.module.css";

/** A subject's facts along time. The page only finds the subject; the timeline module does the rest. */
export function SubjectTimelinePage() {
  const { t } = useTranslation();
  const { subjectId = "" } = useParams();
  const subject = useSubject(subjectId);
  return (
    <>
      <PageHeader
        title={t("timeline.title")}
        intro={t("timeline.intro")}
        back={{
          to: `/subjects/${subjectId}`,
          label: t("timeline.backToSubject", {
            subject: subject.data?.display_label ?? t("subjects.title"),
          }),
        }}
      />
      <div className={styles.stack}>
        {subject.isPending ? (
          <LoadingState />
        ) : subject.isError ? (
          subject.error instanceof ProblemError && subject.error.status === 404 ? (
            <EmptyState
              title={t("subjects.detail.notFound.title")}
              description={t("subjects.detail.notFound.description")}
            />
          ) : (
            <ErrorState message={t("timeline.error")} onRetry={() => void subject.refetch()} />
          )
        ) : (
          <Timeline subjectId={subjectId} />
        )}
      </div>
    </>
  );
}
