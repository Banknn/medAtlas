import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import type { FactType } from "./api";
import { ExtractionPanel } from "./ExtractionPanel";
import { extractionState } from "./extractionState";
import { FactList } from "./FactList";
import { FactTypeFilter } from "./FactTypeFilter";
import { useExtractionRuns, useFacts, useSubjectState } from "./hooks";
import styles from "./VersionFacts.module.css";

/**
 * What a version says: the extraction status (and the action that fits it), then the facts found:
 * conditions, observations, and medication statements. Every fact is shown as an unverified
 * suggestion with the words it came from. The list is read from stored facts, so it is the same
 * whether the run was a moment ago or last week, and it is refreshed when an extraction finishes.
 * It can be limited to one kind, which the server does (so paging counts only that kind). Facts a
 * reviewer rejected are left out unless asked for.
 */
export function VersionFacts({
  documentId,
  versionId,
  parsed,
}: {
  documentId: string;
  versionId: string;
  /** Whether the version has a successful parse, which extraction reads. */
  parsed: boolean;
}) {
  const { t } = useTranslation();
  const subjectState = useSubjectState(documentId);
  const runs = useExtractionRuns(documentId, versionId);
  const state = extractionState(runs.data ?? []);
  const [factType, setFactType] = useState<FactType | undefined>(undefined);
  const [includeRejected, setIncludeRejected] = useState(false);
  const facts = useFacts(documentId, versionId, state.latestSucceeded?.id, {
    enabled: !runs.isPending,
    factType,
    includeRejected,
  });
  const items = facts.data?.pages.flatMap((page) => page.items) ?? [];
  const subjectAssigned = subjectState.data ? subjectState.data === "assigned" : undefined;

  return (
    <>
      {runs.isPending ? (
        <LoadingState label={t("extraction.loading")} />
      ) : runs.isError ? (
        <ErrorState message={t("extraction.loadError")} onRetry={() => void runs.refetch()} />
      ) : (
        <ExtractionPanel
          documentId={documentId}
          versionId={versionId}
          runs={runs.data}
          parsed={parsed}
          subjectAssigned={subjectAssigned}
        />
      )}

      <section aria-labelledby="facts-heading" className={styles.section}>
        <h2 id="facts-heading">{t("facts.heading")}</h2>
        <p className={styles.intro}>{t("facts.intro")}</p>
        {/* Offered once there is something to filter, and kept while a filter is chosen. */}
        {state.latestSucceeded || items.length > 0 || factType !== undefined ? (
          <div className={styles.filters}>
            <FactTypeFilter value={factType} onChange={setFactType} />
            <label className={styles.toggle}>
              <input
                type="checkbox"
                checked={includeRejected}
                onChange={(event) => setIncludeRejected(event.target.checked)}
              />
              {t("facts.includeRejected")}
            </label>
          </div>
        ) : null}

        {facts.isPending ? (
          <LoadingState label={t("facts.loading")} />
        ) : facts.isError ? (
          <ErrorState message={t("facts.error")} onRetry={() => void facts.refetch()} />
        ) : items.length === 0 ? (
          state.active ? (
            <p role="status" className={styles.pending}>
              {t("facts.pending")}
            </p>
          ) : factType !== undefined && state.latestSucceeded ? (
            <EmptyState
              title={t("facts.emptyFiltered.title")}
              description={t("facts.emptyFiltered.description")}
            />
          ) : state.latestSucceeded ? (
            <EmptyState
              title={t("facts.emptyAfterRun.title")}
              description={t("facts.emptyAfterRun.description")}
            />
          ) : (
            <EmptyState title={t("facts.empty.title")} description={t("facts.empty.description")} />
          )
        ) : (
          <>
            {state.active ? (
              <p role="status" className={styles.pending}>
                {t("facts.updating")}
              </p>
            ) : null}
            <FactList facts={items} />
            {facts.hasNextPage ? (
              <div>
                <Button
                  variant="quiet"
                  disabled={facts.isFetchingNextPage}
                  onClick={() => void facts.fetchNextPage()}
                >
                  {facts.isFetchingNextPage ? t("common.loadingMore") : t("common.loadMore")}
                </Button>
              </div>
            ) : null}
          </>
        )}
      </section>
    </>
  );
}
