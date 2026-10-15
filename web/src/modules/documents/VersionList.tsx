import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { buttonClassName } from "@/components/Button";
import { DownloadIcon, ReadIcon } from "@/components/icons";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { formatBytes, formatDateTime, formatPartialDate } from "@/core/format";
import { contentUrl } from "./api";
import { useVersions } from "./hooks";
import styles from "./VersionList.module.css";

/**
 * Every version of a document, oldest first, each with a download of its original bytes. A list, not a
 * table: a version is one thing with a few facts about it, and a list reads the same on a phone.
 */
export function VersionList({ documentId }: { documentId: string }) {
  const { t } = useTranslation();
  const versions = useVersions(documentId);

  if (versions.isPending) return <LoadingState label={t("documents.detail.versionsLoading")} />;
  if (versions.isError) {
    return (
      <ErrorState
        message={t("documents.detail.versionsError")}
        onRetry={() => void versions.refetch()}
      />
    );
  }

  const label = (key: "number" | "mediaType" | "size" | "added" | "documentDate" | "hash") =>
    t(`documents.detail.versionColumns.${key}`);

  return (
    <ol className={styles.list} aria-label={t("documents.detail.versionsCaption")}>
      {versions.data.map((version) => (
        <li key={version.id} className={styles.item}>
          <span className={styles.number}>
            <span aria-hidden="true">v{version.version_number}</span>
            <span className="visually-hidden">
              {label("number")} {version.version_number}
            </span>
          </span>
          <div className={styles.body}>
            <span className={styles.name}>{version.original_filename}</span>
            <span className={styles.meta}>
              <span>
                <span className="visually-hidden">{label("mediaType")}: </span>
                {version.media_type}
              </span>
              <span>
                <span className="visually-hidden">{label("size")}: </span>
                {formatBytes(version.size_bytes)}
              </span>
              <span>
                <span className="visually-hidden">{label("added")}: </span>
                <time dateTime={version.ingested_at}>{formatDateTime(version.ingested_at)}</time>
              </span>
              <span>
                <span>{label("documentDate")}: </span>
                {version.document_date ? (
                  <time dateTime={version.document_date.value}>
                    {formatPartialDate(version.document_date)}
                  </time>
                ) : (
                  t("documents.detail.documentDateNone")
                )}
              </span>
            </span>
            {/* The whole hash is what matters, so assistive technology reads all of it. */}
            <span className={styles.hash}>
              <span aria-hidden="true">SHA-256</span>
              <span className="visually-hidden">{label("hash")}: </span>
              <code>
                <span aria-hidden="true">{version.content_hash.slice(0, 12)}…</span>
                <span className="visually-hidden">{version.content_hash}</span>
              </code>
            </span>
          </div>
          <div className={styles.actions}>
            <Link
              to={`/documents/${documentId}/versions/${version.id}`}
              className={buttonClassName("secondary")}
              aria-label={t("documents.detail.readLabel", {
                name: version.original_filename,
                number: version.version_number,
              })}
            >
              <ReadIcon />
              {t("documents.detail.read")}
            </Link>
            <a
              href={contentUrl(documentId, version.id)}
              download={version.original_filename}
              className={buttonClassName("secondary")}
              aria-label={t("documents.detail.downloadLabel", {
                name: version.original_filename,
                number: version.version_number,
              })}
            >
              <DownloadIcon />
              {t("documents.detail.download")}
            </a>
          </div>
        </li>
      ))}
    </ol>
  );
}
