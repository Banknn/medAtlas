import { type ReactNode, useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";
import { Button } from "@/components/Button";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { ProblemError } from "@/core/api/problem";
import { formatDateTime, formatPartialDate } from "@/core/format";
import { useParseRuns, useSegments, useVersion } from "./hooks";
import { ParseHistory } from "./ParseHistory";
import { ParseStatus } from "./ParseStatus";
import { parseState } from "./parseState";
import { SegmentList } from "./SegmentList";
import styles from "./VersionViewer.module.css";

const PARSE_PARAM = "parse";
const SEGMENT_PARAM = "segment";

/**
 * One version of a document, read as the sections and paragraphs a parse found in it. The main column
 * has the parse status (the action that fits it) and the text; the margin has the history of parses.
 * Which parse's text is shown is kept in the address (`?parse=`), so it can be shared and the back
 * button works. With none chosen, the latest successful parse is shown.
 *
 * `afterParse` is a place in the main column, right after the parse status, for what is built on the
 * parse (the page puts the extraction there). It is told whether a parse has succeeded. This module
 * does not know what is put there, so it depends on nothing that depends on it.
 */
export function VersionViewer({
  documentId,
  versionId,
  afterParse,
}: {
  documentId: string;
  versionId: string;
  afterParse?: (parse: { parsed: boolean }) => ReactNode;
}) {
  const { t } = useTranslation();
  const version = useVersion(documentId, versionId);
  const runs = useParseRuns(documentId, versionId);
  const [params, setParams] = useSearchParams();
  const chosen = params.get(PARSE_PARAM) ?? undefined;
  const state = parseState(runs.data ?? []);
  const segments = useSegments(documentId, versionId, chosen, state.latestSucceeded?.id, {
    enabled: runs.isSuccess && (chosen !== undefined || state.latestSucceeded !== undefined),
  });
  const back = { to: `/documents/${documentId}`, label: t("viewer.back") };
  const focusPath = params.get(SEGMENT_PARAM) ?? undefined;
  const loaded = segments.data?.pages.flatMap((page) => page.items) ?? [];
  const { hasNextPage, fetchNextPage } = segments;
  const missing = focusPath !== undefined && !loaded.some((segment) => segment.path === focusPath);
  // The passage a link names may be on a later page of the text: read on until it is on the page.
  // Reading on follows the pages that have arrived and asks once for the next one after each, so it
  // does not depend on seeing the screen's "loading the next page" state (a response can come back
  // before that state is ever shown), and a page that fails to load is not asked for again in a loop:
  // what the page then offers (Try again) is the person's to press.
  const readOn = `${chosen ?? ""}|${state.latestSucceeded?.id ?? ""}|${focusPath ?? ""}|${segments.data?.pages.length ?? 0}`;
  const askedFor = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (!missing || !hasNextPage || askedFor.current === readOn) return;
    askedFor.current = readOn;
    void fetchNextPage();
  }, [missing, hasNextPage, readOn, fetchNextPage]);

  if (version.isPending) {
    return (
      <>
        <PageHeader title={t("documents.title")} back={back} />
        <LoadingState label={t("viewer.loading")} />
      </>
    );
  }
  if (version.isError) {
    const missing = version.error instanceof ProblemError && version.error.status === 404;
    return (
      <>
        <PageHeader
          title={missing ? t("viewer.notFound.title") : t("documents.title")}
          back={back}
          intro={missing ? t("viewer.notFound.description") : undefined}
        />
        {missing ? null : (
          <ErrorState
            title={t("viewer.loadError.title")}
            message={t("viewer.loadError.message")}
            onRetry={() => void version.refetch()}
          />
        )}
      </>
    );
  }

  const shown = segments.data?.pages[0]?.parse_run;
  const items = loaded;
  const showParse = (runId: string) => setParams({ [PARSE_PARAM]: runId });

  return (
    <>
      <PageHeader
        title={version.data.original_filename}
        back={back}
        intro={t("viewer.intro", { number: version.data.version_number })}
      />
      <div className={styles.layout}>
        <div className={styles.main}>
          <p className={styles.caption}>
            {version.data.document_date
              ? t("viewer.documentDate", { date: formatPartialDate(version.data.document_date) })
              : t("viewer.noDocumentDate")}
          </p>
          {runs.isPending ? (
            <LoadingState label={t("processing.history.loading")} />
          ) : runs.isError ? (
            <ErrorState
              message={t("processing.history.error")}
              onRetry={() => void runs.refetch()}
            />
          ) : (
            <ParseStatus documentId={documentId} versionId={versionId} runs={runs.data} />
          )}

          {runs.isSuccess ? afterParse?.({ parsed: state.latestSucceeded !== undefined }) : null}

          <section aria-labelledby="text-heading" className={styles.section}>
            <h2 id="text-heading">{t("viewer.textHeading")}</h2>
            {shown ? (
              <p className={styles.caption}>
                {t("viewer.parseCaption", {
                  parser: `${shown.component_name} ${shown.component_version}`,
                  when: formatDateTime(shown.finished_at ?? shown.queued_at),
                })}{" "}
                {shown.id !== state.latestSucceeded?.id ? t("viewer.earlierParse") : null}
              </p>
            ) : null}

            {runs.isPending || runs.isError ? null : segments.isPending &&
              segments.fetchStatus === "idle" ? (
              // Nothing to read yet: no parse has succeeded and none was asked for by name.
              state.active ? (
                <p role="status" className={styles.pending}>
                  {t("viewer.textPending")}
                </p>
              ) : (
                <EmptyState
                  title={t("viewer.none.title")}
                  description={t("viewer.none.description")}
                />
              )
            ) : segments.isPending ? (
              <LoadingState label={t("viewer.textLoading")} />
            ) : segments.isError ? (
              segments.error instanceof ProblemError && segments.error.status === 404 ? (
                <EmptyState
                  title={t("viewer.parseMissing.title")}
                  description={t("viewer.parseMissing.description")}
                />
              ) : (
                <ErrorState
                  message={t("viewer.textError")}
                  onRetry={() => void segments.refetch()}
                />
              )
            ) : items.length === 0 ? (
              <EmptyState
                title={t("viewer.empty.title")}
                description={t("viewer.empty.description")}
              />
            ) : (
              <>
                <SegmentList segments={items} focusPath={focusPath} />
                {segments.hasNextPage ? (
                  <div>
                    <Button
                      variant="quiet"
                      disabled={segments.isFetchingNextPage}
                      onClick={() => void segments.fetchNextPage()}
                    >
                      {segments.isFetchingNextPage ? t("common.loadingMore") : t("common.loadMore")}
                    </Button>
                  </div>
                ) : null}
              </>
            )}
          </section>
        </div>

        <aside className={styles.rail} aria-label={t("processing.history.heading")}>
          <section aria-labelledby="history-heading" className={styles.railSection}>
            <h2 id="history-heading">{t("processing.history.heading")}</h2>
            {runs.isSuccess ? (
              <ParseHistory runs={runs.data} shownRunId={shown?.id} onShow={showParse} />
            ) : null}
          </section>
        </aside>
      </div>
    </>
  );
}
