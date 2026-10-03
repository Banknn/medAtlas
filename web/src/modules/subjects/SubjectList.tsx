import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button } from "@/components/Button";
import { PeopleIcon } from "@/components/icons";
import { RecordCell, RecordList, RecordRow } from "@/components/RecordList";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { formatDateTimeShort, formatPartialDate } from "@/core/format";
import { useSubjects } from "./hooks";
import styles from "./SubjectList.module.css";

/** Subjects, newest first, with "load more" paging. Handles loading, error, and empty states. */
export function SubjectList() {
  const { t } = useTranslation();
  const subjects = useSubjects();

  if (subjects.isPending) return <LoadingState label={t("subjects.loading")} />;
  if (subjects.isError) {
    return (
      <ErrorState
        title={t("subjects.loadError.title")}
        message={t("subjects.loadError.message")}
        onRetry={() => void subjects.refetch()}
      />
    );
  }

  const items = subjects.data.pages.flatMap((page) => page.items);
  if (items.length === 0) {
    return (
      <EmptyState title={t("subjects.empty.title")} description={t("subjects.empty.description")} />
    );
  }

  return (
    <div>
      <RecordList
        label={t("subjects.caption")}
        columns={[
          t("subjects.columns.label"),
          t("subjects.columns.recordedSex"),
          t("subjects.columns.birthDate"),
          t("subjects.columns.created"),
        ]}
        template="minmax(0, 1.6fr) minmax(7rem, 1fr) minmax(9rem, 1.2fr) minmax(10rem, 1.1fr)"
      >
        {items.map((subject) => (
          <RecordRow
            key={subject.id}
            primary={
              <span className={styles.name}>
                <PeopleIcon className={styles.glyph} />
                <Link to={`/subjects/${subject.id}`}>{subject.display_label}</Link>
              </span>
            }
          >
            <RecordCell label={t("subjects.columns.recordedSex")}>
              {subject.recorded_sex
                ? t(`subjects.sex.${subject.recorded_sex}`)
                : t("common.notRecorded")}
            </RecordCell>
            <RecordCell label={t("subjects.columns.birthDate")}>
              {subject.birth_date ? formatPartialDate(subject.birth_date) : t("common.notRecorded")}
            </RecordCell>
            <RecordCell label={t("subjects.columns.created")}>
              <time dateTime={subject.created_at}>{formatDateTimeShort(subject.created_at)}</time>
            </RecordCell>
          </RecordRow>
        ))}
      </RecordList>
      {subjects.hasNextPage ? (
        <Button
          onClick={() => void subjects.fetchNextPage()}
          disabled={subjects.isFetchingNextPage}
          className={styles.more}
        >
          {subjects.isFetchingNextPage ? t("common.loadingMore") : t("common.loadMore")}
        </Button>
      ) : null}
    </div>
  );
}
