import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button, buttonClassName } from "@/components/Button";
import { Message } from "@/components/Message";
import { StatusIndicator } from "@/components/StatusIndicator";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import { formatDateTime } from "@/core/format";
import { useChunkRuns, useDocumentSubject, useStartChunking } from "./hooks";
import { PREPARE_STATUS_TONES, prepareState } from "./prepareState";
import styles from "./VersionSearch.module.css";

/**
 * Where the latest preparation of a version for search stands, and the one action that fits that
 * state. Preparing splits the parsed text into passages a search can find; it changes nothing in the
 * document and calls no model. It needs a parse and a subject, and the panel says which is missing.
 * The status is a live region, so a change is announced without moving focus. A failure says why in
 * the app's own words, chosen by the run's error code; the run holds no detail to show.
 */
export function VersionSearch({
  documentId,
  versionId,
  parsed,
}: {
  documentId: string;
  versionId: string;
  /** Whether the version has a successful parse to read. */
  parsed: boolean;
}) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const runs = useChunkRuns(documentId, versionId);
  const subject = useDocumentSubject(documentId);
  const start = useStartChunking(documentId, versionId);

  if (runs.isPending) {
    return (
      <section aria-labelledby="search-prepare-heading" className={styles.panel}>
        <h2 id="search-prepare-heading">{t("search.prepare.heading")}</h2>
        <LoadingState label={t("search.prepare.loading")} />
      </section>
    );
  }
  if (runs.isError) {
    return (
      <section aria-labelledby="search-prepare-heading" className={styles.panel}>
        <h2 id="search-prepare-heading">{t("search.prepare.heading")}</h2>
        <ErrorState message={t("search.prepare.loadError")} onRetry={() => void runs.refetch()} />
      </section>
    );
  }

  const { latest } = prepareState(runs.data);
  const status = latest?.status ?? "none";
  const subjectId = subject.data?.subjectId ?? null;
  const subjectMissing = subject.isSuccess && subjectId === null;
  const blocked = !parsed || subjectMissing;
  const action =
    status === "none"
      ? { label: t("search.prepare.start"), variant: "primary" as const }
      : status === "succeeded"
        ? { label: t("search.prepare.again"), variant: "secondary" as const }
        : status === "failed"
          ? { label: t("search.prepare.retry"), variant: "primary" as const }
          : undefined; // queued or running: nothing to do but wait

  return (
    <section aria-labelledby="search-prepare-heading" className={styles.panel}>
      <h2 id="search-prepare-heading">{t("search.prepare.heading")}</h2>
      <p className={styles.intro}>{t("search.prepare.intro")}</p>

      <div role="status" className={styles.status}>
        <div className={styles.line}>
          <StatusIndicator tone={latest ? PREPARE_STATUS_TONES[latest.status] : "neutral"}>
            {t(`search.prepare.status.${status}`)}
          </StatusIndicator>
          {latest && latest.attempt > 1 ? (
            <span className={styles.attempt}>
              {t("search.prepare.attempt", { number: latest.attempt })}
            </span>
          ) : null}
        </div>
        {latest?.finished_at ? (
          <dl className={styles.details}>
            <div>
              <dt>{t("search.prepare.finished")}</dt>
              <dd>
                <time dateTime={latest.finished_at}>{formatDateTime(latest.finished_at)}</time>
              </dd>
            </div>
          </dl>
        ) : null}
        {latest?.status === "queued" ? (
          <p className={styles.hint}>{t("search.prepare.queuedHint")}</p>
        ) : null}
        {latest?.status === "failed" && latest.error_code ? (
          <Message tone="error" announce={false}>
            {t(`search.prepare.error.${latest.error_code}`)}
          </Message>
        ) : null}
      </div>

      {!parsed ? (
        <Message tone="info" announce={false}>
          {t("search.prepare.needsParse")}
        </Message>
      ) : null}
      {subjectMissing ? (
        <Message tone="info" announce={false}>
          {t("search.prepare.needsSubject")}{" "}
          <Link to={`/documents/${documentId}`}>{t("search.prepare.assignLink")}</Link>
        </Message>
      ) : null}
      {start.isError ? <Message tone="error">{errorMessage(start.error)}</Message> : null}
      {start.isSuccess && start.data.status === "succeeded" ? (
        <Message tone="info">{t("search.prepare.alreadyPrepared")}</Message>
      ) : null}
      {status === "none" || status === "succeeded" ? (
        <p className={styles.hint}>{t("search.prepare.lockNote")}</p>
      ) : null}

      <div className={styles.actions}>
        {action ? (
          <Button
            variant={action.variant}
            disabled={start.isPending || blocked}
            onClick={() => start.mutate()}
          >
            {start.isPending ? t("search.prepare.starting") : action.label}
          </Button>
        ) : null}
        {status === "succeeded" && subjectId ? (
          <Link className={buttonClassName("secondary")} to={`/subjects/${subjectId}/search`}>
            {t("search.prepare.searchLink")}
          </Link>
        ) : null}
      </div>
    </section>
  );
}
