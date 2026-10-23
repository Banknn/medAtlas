import { useTranslation } from "react-i18next";
import { useParams } from "react-router";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { ProblemError } from "@/core/api/problem";
import { SubjectSearch } from "@/modules/search/SubjectSearch";
import { useSubject } from "@/modules/subjects/hooks";
import styles from "./pages.module.css";

/** Search inside one subject. The page only finds the subject; the search module does the rest. */
export function SubjectSearchPage() {
  const { t } = useTranslation();
  const { subjectId = "" } = useParams();
  const subject = useSubject(subjectId);
  return (
    <>
      <PageHeader
        title={t("search.title")}
        intro={t("search.intro")}
        back={{
          to: `/subjects/${subjectId}`,
          label: t("search.backToSubject", {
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
            <ErrorState message={t("search.error")} onRetry={() => void subject.refetch()} />
          )
        ) : (
          <SubjectSearch subjectId={subjectId} />
        )}
      </div>
    </>
  );
}
