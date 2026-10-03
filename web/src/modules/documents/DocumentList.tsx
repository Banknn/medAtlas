import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button } from "@/components/Button";
import { DocumentIcon } from "@/components/icons";
import { RecordCell, RecordList, RecordRow } from "@/components/RecordList";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { formatDateTimeShort } from "@/core/format";
import type { DocumentFilters } from "./api";
import styles from "./DocumentList.module.css";
import { useDocuments } from "./hooks";
import { SubjectStateIndicator } from "./SubjectStateIndicator";

interface DocumentListProps {
  filters: DocumentFilters;
  /** Hide the subject where every row has the same subject (a subject's own page). */
  showSubject?: boolean;
}

/** Documents, newest first, with "load more" paging. Handles loading, error, and empty states. */
export function DocumentList({ filters, showSubject = true }: DocumentListProps) {
  const { t } = useTranslation();
  const documents = useDocuments(filters);

  if (documents.isPending) return <LoadingState label={t("documents.loading")} />;
  if (documents.isError) {
    return (
      <ErrorState
        title={t("documents.loadError.title")}
        message={t("documents.loadError.message")}
        onRetry={() => void documents.refetch()}
      />
    );
  }

  const items = documents.data.pages.flatMap((page) => page.items);
  if (items.length === 0) {
    const key =
      filters.state === "unassigned"
        ? "emptyUnassigned"
        : filters.state === "assigned"
          ? "emptyAssigned"
          : "empty";
    return (
      <EmptyState
        title={t(`documents.${key}.title`)}
        description={t(`documents.${key}.description`)}
      />
    );
  }

  const columns = [
    t("documents.columns.file"),
    ...(showSubject ? [t("documents.columns.subject")] : []),
    t("documents.columns.type"),
    t("documents.columns.versions"),
    t("documents.columns.added"),
  ];
  const template = showSubject
    ? "minmax(0, 2.2fr) minmax(7rem, 1.1fr) minmax(7rem, 1fr) minmax(6rem, 0.8fr) minmax(10rem, 1.1fr)"
    : "minmax(0, 2.4fr) minmax(7rem, 1fr) minmax(6rem, 0.8fr) minmax(10rem, 1.1fr)";

  return (
    <div>
      <RecordList label={t("documents.caption")} columns={columns} template={template}>
        {items.map((document) => (
          <RecordRow
            key={document.id}
            primary={
              <span className={styles.file}>
                <DocumentIcon className={styles.glyph} />
                <span className={styles.fileText}>
                  <Link to={`/documents/${document.id}`}>
                    {document.latest_version.original_filename}
                  </Link>
                  {document.source_description ? (
                    <span className={styles.description}>{document.source_description}</span>
                  ) : null}
                </span>
              </span>
            }
          >
            {showSubject ? (
              <RecordCell label={t("documents.columns.subject")}>
                {document.subject_id ? (
                  <Link to={`/subjects/${document.subject_id}`}>
                    {document.subject_display_label ?? document.subject_id}
                  </Link>
                ) : (
                  <SubjectStateIndicator state={document.subject_state} />
                )}
              </RecordCell>
            ) : null}
            <RecordCell label={t("documents.columns.type")}>
              {t(`documents.type.${document.document_type}`)}
            </RecordCell>
            <RecordCell label={t("documents.columns.versions")}>
              {t("documents.versionCount", { count: document.version_count })}
            </RecordCell>
            <RecordCell label={t("documents.columns.added")}>
              <time dateTime={document.latest_version.ingested_at}>
                {formatDateTimeShort(document.latest_version.ingested_at)}
              </time>
            </RecordCell>
          </RecordRow>
        ))}
      </RecordList>
      {documents.hasNextPage ? (
        <Button
          onClick={() => void documents.fetchNextPage()}
          disabled={documents.isFetchingNextPage}
          className={styles.more}
        >
          {documents.isFetchingNextPage ? t("common.loadingMore") : t("common.loadMore")}
        </Button>
      ) : null}
    </div>
  );
}
