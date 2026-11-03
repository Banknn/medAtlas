import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button, buttonClassName } from "@/components/Button";
import { Message } from "@/components/Message";
import { StatusIndicator } from "@/components/StatusIndicator";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import { formatDateTime } from "@/core/format";
import { embedState } from "./embedState";
import { useChunkRuns, useDocumentSubject, useEmbedRuns, useStartEmbedding } from "./hooks";
import { PREPARE_STATUS_TONES } from "./prepareState";
import styles from "./VersionSearch.module.css";

/**
 * Where the latest embedding of a version stands, and the one action that fits. Embedding turns the
 * passages the version was prepared into into vectors, with a test-only fake embedder that compares
 * patterns of characters and understands no word, language, or medicine; it changes nothing in the
 * document and calls no model. It needs a successful preparation for search (and so a subject), and
 * the panel says when one is missing, and when the embedding was made from an earlier preparation,
 * which a search by meaning does not read. The status is a live region; a failure says why in the
 * app's own words, chosen by the run's error code.
 */
export function VersionEmbedding({
  documentId,
  versionId,
}: {
  documentId: string;
  versionId: string;
}) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const embeds = useEmbedRuns(documentId, versionId);
  const chunks = useChunkRuns(documentId, versionId);
  const subject = useDocumentSubject(documentId);
  const start = useStartEmbedding(documentId, versionId);

  if (embeds.isPending || chunks.isPending) {
    return (
      <section aria-labelledby="search-embed-heading" className={styles.panel}>
        <h2 id="search-embed-heading">{t("search.embed.heading")}</h2>
        <LoadingState label={t("search.embed.loading")} />
      </section>
    );
  }
  if (embeds.isError || chunks.isError) {
    return (
      <section aria-labelledby="search-embed-heading" className={styles.panel}>
        <h2 id="search-embed-heading">{t("search.embed.heading")}</h2>
        <ErrorState
          message={t("search.embed.loadError")}
          onRetry={() => {
            void embeds.refetch();
            void chunks.refetch();
          }}
        />
      </section>
    );
  }

  const { latest, prepared, fromOlderPreparation } = embedState(embeds.data, chunks.data);
  const status = latest?.status ?? "none";
  const subjectId = subject.data?.subjectId ?? null;
  const action =
    status === "none"
      ? { label: t("search.embed.start"), variant: "primary" as const }
      : status === "succeeded"
        ? {
            label: t("search.embed.again"),
            variant: fromOlderPreparation ? ("primary" as const) : ("secondary" as const),
          }
        : status === "failed"
          ? { label: t("search.embed.retry"), variant: "primary" as const }
          : undefined; // queued or running: nothing to do but wait

  return (
    <section aria-labelledby="search-embed-heading" className={styles.panel}>
      <h2 id="search-embed-heading">{t("search.embed.heading")}</h2>
      <p className={styles.intro}>{t("search.embed.intro")}</p>

      <div role="status" className={styles.status}>
        <div className={styles.line}>
          <StatusIndicator tone={latest ? PREPARE_STATUS_TONES[latest.status] : "neutral"}>
            {t(`search.embed.status.${status}`)}
          </StatusIndicator>
          {latest && latest.attempt > 1 ? (
            <span className={styles.attempt}>
              {t("search.prepare.attempt", { number: latest.attempt })}
            </span>
          ) : null}
        </div>
        {latest?.model ? (
          <p className={styles.hint}>
            {t("search.semantic.embedder", { model: latest.model, provider: latest.provider })}
          </p>
        ) : null}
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
            {t(`search.embed.error.${latest.error_code}`)}
          </Message>
        ) : null}
      </div>

      {!prepared ? (
        <Message tone="info" announce={false}>
          {t("search.embed.needsPrepared")}
        </Message>
      ) : null}
      {fromOlderPreparation ? (
        <Message tone="info" announce={false}>
          {t("search.embed.staleChunking")}
        </Message>
      ) : null}
      {subject.isSuccess && subjectId === null ? (
        <Message tone="info" announce={false}>
          {t("search.prepare.needsSubject")}{" "}
          <Link to={`/documents/${documentId}`}>{t("search.prepare.assignLink")}</Link>
        </Message>
      ) : null}
      {start.isError ? <Message tone="error">{errorMessage(start.error)}</Message> : null}
      {start.isSuccess && start.data.status === "succeeded" ? (
        <Message tone="info">{t("search.embed.alreadyEmbedded")}</Message>
      ) : null}
      {status === "none" || status === "succeeded" ? (
        <p className={styles.hint}>{t("search.embed.lockNote")}</p>
      ) : null}

      <div className={styles.actions}>
        {action ? (
          <Button
            variant={action.variant}
            disabled={start.isPending || !prepared || subjectId === null}
            onClick={() => start.mutate()}
          >
            {start.isPending ? t("search.embed.starting") : action.label}
          </Button>
        ) : null}
        {status === "succeeded" && subjectId && !fromOlderPreparation ? (
          <Link
            className={buttonClassName("secondary")}
            to={`/subjects/${subjectId}/search?mode=semantic`}
          >
            {t("search.prepare.searchLink")}
          </Link>
        ) : null}
      </div>
    </section>
  );
}
