import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { useNormalizationRuns, useVersionMappings } from "./hooks";
import { MappingItem } from "./MappingItem";
import { NormalizationPanel } from "./NormalizationPanel";
import { normalizationState } from "./runState";
import styles from "./VersionMappings.module.css";

/**
 * What the wordings of a version's facts were matched to: the matching status (and the action that
 * fits it), then each wording beside the concept it was matched to. The list is read from stored
 * mappings, so it is the same whether the run was a moment ago or last week, and it is refreshed
 * when a normalization finishes. Mappings a reviewer rejected are left out unless asked for. Every
 * mapping starts as a suggestion: nothing here says the concept is right until a person decides.
 */
export function VersionMappings({
  documentId,
  versionId,
}: {
  documentId: string;
  versionId: string;
}) {
  const { t } = useTranslation();
  const runs = useNormalizationRuns(documentId, versionId);
  const state = normalizationState(runs.data ?? []);
  const [includeRejected, setIncludeRejected] = useState(false);
  const mappings = useVersionMappings(documentId, versionId, state.latestSucceeded?.id, {
    enabled: !runs.isPending,
    includeRejected,
  });
  const items = mappings.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <>
      {runs.isPending ? (
        <LoadingState label={t("normalization.loading")} />
      ) : runs.isError ? (
        <ErrorState message={t("normalization.loadError")} onRetry={() => void runs.refetch()} />
      ) : (
        <NormalizationPanel documentId={documentId} versionId={versionId} runs={runs.data} />
      )}

      <section aria-labelledby="mappings-heading" className={styles.section}>
        <h2 id="mappings-heading">{t("mappings.heading")}</h2>
        <p className={styles.intro}>{t("mappings.intro")}</p>
        {state.latestSucceeded || items.length > 0 || includeRejected ? (
          <label className={styles.toggle}>
            <input
              type="checkbox"
              checked={includeRejected}
              onChange={(event) => setIncludeRejected(event.target.checked)}
            />
            {t("mappings.includeRejected")}
          </label>
        ) : null}

        {mappings.isPending ? (
          <LoadingState label={t("mappings.loading")} />
        ) : mappings.isError ? (
          <ErrorState message={t("mappings.error")} onRetry={() => void mappings.refetch()} />
        ) : items.length === 0 ? (
          state.active ? (
            <p role="status" className={styles.pending}>
              {t("mappings.pending")}
            </p>
          ) : state.latestSucceeded ? (
            <EmptyState
              title={t("mappings.emptyAfterRun.title")}
              description={t("mappings.emptyAfterRun.description")}
            />
          ) : (
            <EmptyState
              title={t("mappings.empty.title")}
              description={t("mappings.empty.description")}
            />
          )
        ) : (
          <>
            {state.active ? (
              <p role="status" className={styles.pending}>
                {t("mappings.updating")}
              </p>
            ) : null}
            <ul className={styles.list} aria-label={t("mappings.caption")}>
              {items.map((mapping) => (
                <MappingItem key={mapping.id} mapping={mapping} />
              ))}
            </ul>
            {mappings.hasNextPage ? (
              <div>
                <Button
                  variant="quiet"
                  disabled={mappings.isFetchingNextPage}
                  onClick={() => void mappings.fetchNextPage()}
                >
                  {mappings.isFetchingNextPage ? t("common.loadingMore") : t("common.loadMore")}
                </Button>
              </div>
            ) : null}
          </>
        )}
      </section>
    </>
  );
}
