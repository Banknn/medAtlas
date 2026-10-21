import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";
import { Button } from "@/components/Button";
import { Message } from "@/components/Message";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { MAPPING_FIELDS, MAPPING_STATES, type MappingField, type MappingState } from "./api";
import { useReviewMapping, useReviewMappings } from "./hooks";
import styles from "./MappingReview.module.css";
import { MappingReviewDetail } from "./MappingReviewDetail";
import { MappingReviewFilters } from "./MappingReviewFilters";
import { MappingReviewList } from "./MappingReviewList";
import { type MappingDecided, useMappingDecisionFlow } from "./useMappingDecisionFlow";

const parseState = (value: string | null): MappingState =>
  MAPPING_STATES.find((state) => state === value) ?? "unverified";
const parseField = (value: string | null): MappingField | undefined =>
  MAPPING_FIELDS.find((field) => field === value);

/**
 * Where a reviewer works through mappings: which ones to show, the list, and the mapping chosen from
 * it beside the words it came from. What is shown is kept in the address (`?state=`, `?field=`,
 * `?mapping=`), so a mapping can be linked to, bookmarked, and returned to with the back button.
 * After a mapping is settled in the queue the next one opens; the last decision can be undone.
 */
export function MappingReview() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const state = parseState(params.get("state"));
  const field = parseField(params.get("field"));
  const selectedId = params.get("mapping") ?? undefined;
  const [last, setLast] = useState<MappingDecided>();

  const list = useReviewMappings(state, field);
  const items = list.data?.pages.flatMap((page) => page.items) ?? [];
  const item = useReviewMapping(selectedId);

  const show = useCallback(
    (
      next: { state?: MappingState; field?: MappingField | null; mapping?: string | null },
      replace = false,
    ) =>
      setParams(
        (current) => {
          const updated = new URLSearchParams(current);
          for (const [key, value] of Object.entries(next)) {
            if (value === null || value === undefined) updated.delete(key);
            else updated.set(key, value);
          }
          return updated;
        },
        { replace },
      ),
    [setParams],
  );

  const flow = useMappingDecisionFlow((decided, decidedItem) => {
    setLast(decided);
    if (decided.decision === "reopen") {
      // Undone, or reopened from a decided list: it is unverified again, so show it where it is.
      show({ state: "unverified", mapping: decided.mappingId });
      return;
    }
    if (state === "unverified" && decidedItem) {
      // Settled in the queue: carry on with the next mapping.
      const at = items.findIndex((entry) => entry.mapping.id === decidedItem.mapping.id);
      const next = items[at + 1] ?? items[at - 1];
      if (next) show({ mapping: next.mapping.id });
    }
  });

  // Open the first mapping when none is chosen.
  const firstId = items[0]?.mapping.id;
  useEffect(() => {
    if (selectedId === undefined && firstId !== undefined) show({ mapping: firstId }, true);
  }, [selectedId, firstId, show]);

  // A form or an error belongs to the mapping it was opened on.
  const { reset } = flow;
  // biome-ignore lint/correctness/useExhaustiveDependencies: reset whenever another mapping is opened
  useEffect(() => reset(), [selectedId, reset]);

  const at = items.findIndex((entry) => entry.mapping.id === selectedId);
  const nextId = at >= 0 ? items[at + 1]?.mapping.id : items[0]?.mapping.id;
  const previousId = at > 0 ? items[at - 1]?.mapping.id : undefined;

  return (
    <div className={styles.workspace}>
      <MappingReviewFilters
        state={state}
        field={field}
        onState={(next) => show({ state: next, mapping: null })}
        onField={(next) => show({ field: next ?? null, mapping: null })}
      />

      {last ? (
        <div className={styles.status} role="status">
          <Message tone="success" announce={false}>
            {t(`mappingReview.decision.done.${last.decision}`)}
          </Message>
          {last.decision !== "reopen" ? (
            <Button variant="quiet" disabled={flow.busy} onClick={() => flow.undo(last)}>
              {t("mappingReview.decision.undo")}
            </Button>
          ) : null}
        </div>
      ) : null}

      <div className={styles.columns}>
        <section className={styles.list} aria-label={t("mappingReview.queue.label")}>
          {list.isPending ? (
            <LoadingState label={t("mappingReview.queue.loading")} />
          ) : list.isError ? (
            <ErrorState
              message={t("mappingReview.queue.error")}
              onRetry={() => void list.refetch()}
            />
          ) : items.length === 0 ? (
            field !== undefined ? (
              <EmptyState
                title={t("mappingReview.empty.filtered.title")}
                description={t("mappingReview.empty.filtered.description")}
              />
            ) : (
              <EmptyState
                title={t(`mappingReview.empty.${state}.title`)}
                description={t(`mappingReview.empty.${state}.description`)}
              />
            )
          ) : (
            <MappingReviewList
              items={items}
              selectedId={selectedId}
              onSelect={(mappingId) => show({ mapping: mappingId })}
              hasMore={list.hasNextPage}
              loadingMore={list.isFetchingNextPage}
              onLoadMore={() => void list.fetchNextPage()}
            />
          )}
        </section>

        <div className={styles.detail}>
          {selectedId === undefined ? (
            <p className={styles.choose}>{t("mappingReview.detail.choose")}</p>
          ) : (
            <MappingReviewDetail
              query={item}
              flow={flow}
              onPrevious={previousId ? () => show({ mapping: previousId }) : undefined}
              onNext={nextId ? () => show({ mapping: nextId }) : undefined}
            />
          )}
        </div>
      </div>
    </div>
  );
}
