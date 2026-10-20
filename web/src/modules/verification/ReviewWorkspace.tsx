import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";
import { Button } from "@/components/Button";
import { FACT_TYPES, type FactType, type VerificationState } from "@/components/fact/types";
import { Message } from "@/components/Message";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { REVIEW_STATES } from "./api";
import { useReviewFacts, useReviewItem } from "./hooks";
import { ReviewDetail } from "./ReviewDetail";
import { ReviewFilters } from "./ReviewFilters";
import { ReviewList } from "./ReviewList";
import styles from "./ReviewWorkspace.module.css";
import { ShortcutsHelp } from "./ShortcutsHelp";
import { type Decided, useDecisionFlow } from "./useDecisionFlow";
import { type Shortcut, useReviewShortcuts } from "./useReviewShortcuts";

const parseState = (value: string | null): VerificationState =>
  REVIEW_STATES.find((state) => state === value) ?? "unverified";
const parseFactType = (value: string | null): FactType | undefined =>
  FACT_TYPES.find((type) => type === value);

/**
 * Where a reviewer works through facts: which ones to show, the list, and the fact chosen from it
 * beside the words it points to. What is shown is kept in the address (`?state=`, `?type=`,
 * `?fact=`), so a fact can be linked to, bookmarked, and returned to with the back button. After a
 * fact is settled in the queue the next one opens; the last decision can be undone.
 */
export function ReviewWorkspace() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const state = parseState(params.get("state"));
  const factType = parseFactType(params.get("type"));
  const selectedId = params.get("fact") ?? undefined;
  const [last, setLast] = useState<Decided>();

  const list = useReviewFacts(state, factType);
  const items = list.data?.pages.flatMap((page) => page.items) ?? [];
  const item = useReviewItem(selectedId);

  const show = useCallback(
    (
      next: { state?: VerificationState; type?: FactType | null; fact?: string | null },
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

  const flow = useDecisionFlow((decided, decidedItem) => {
    setLast(decided);
    if (decided.decision === "reopen") {
      // Undone, or reopened from a decided list: it is unverified again, so show it where it is.
      show({ state: "unverified", fact: decided.factId });
      return;
    }
    if (state === "unverified" && decidedItem) {
      // Settled in the queue: carry on with the next fact.
      const at = items.findIndex((entry) => entry.fact.id === decidedItem.fact.id);
      const next = items[at + 1] ?? items[at - 1];
      if (next) show({ fact: next.fact.id });
    }
  });

  // Open the first fact when none is chosen.
  const firstId = items[0]?.fact.id;
  useEffect(() => {
    if (selectedId === undefined && firstId !== undefined) show({ fact: firstId }, true);
  }, [selectedId, firstId, show]);

  // A form or an error belongs to the fact it was opened on.
  const { reset } = flow;
  // biome-ignore lint/correctness/useExhaustiveDependencies: reset whenever another fact is opened
  useEffect(() => reset(), [selectedId, reset]);

  const at = items.findIndex((entry) => entry.fact.id === selectedId);
  const nextId = at >= 0 ? items[at + 1]?.fact.id : items[0]?.fact.id;
  const previousId = at > 0 ? items[at - 1]?.fact.id : undefined;
  const current = item.data;
  const available = current !== undefined && !flow.busy && flow.mode === "idle";

  const handlers: Partial<Record<Shortcut, () => void>> = {};
  if (nextId) handlers.next = () => show({ fact: nextId });
  if (previousId) handlers.previous = () => show({ fact: previousId });
  if (available && current.fact.verification_state === "unverified") {
    handlers.verify = () => flow.verify(current);
    handlers.correct = () => flow.open("correct");
    handlers.reject = () => flow.open("reject");
  }
  if (available && current.fact.verification_state !== "unverified") {
    handlers.reopen = () => flow.reopen(current);
  }
  useReviewShortcuts(handlers);

  return (
    <div className={styles.workspace}>
      <ReviewFilters
        state={state}
        factType={factType}
        onState={(next) => show({ state: next, fact: null })}
        onFactType={(next) => show({ type: next ?? null, fact: null })}
      />

      {last ? (
        <div className={styles.status} role="status">
          <Message tone="success" announce={false}>
            {t(`review.decision.done.${last.decision}`)}
          </Message>
          {last.decision !== "reopen" ? (
            <Button variant="quiet" disabled={flow.busy} onClick={() => flow.undo(last)}>
              {t("review.decision.undo")}
            </Button>
          ) : null}
        </div>
      ) : null}

      <div className={styles.columns}>
        <section className={styles.list} aria-label={t("review.queue.label")}>
          {list.isPending ? (
            <LoadingState label={t("review.queue.loading")} />
          ) : list.isError ? (
            <ErrorState message={t("review.queue.error")} onRetry={() => void list.refetch()} />
          ) : items.length === 0 ? (
            factType !== undefined ? (
              <EmptyState
                title={t("review.empty.filtered.title")}
                description={t("review.empty.filtered.description")}
              />
            ) : (
              <EmptyState
                title={t(`review.empty.${state}.title`)}
                description={t(`review.empty.${state}.description`)}
              />
            )
          ) : (
            <ReviewList
              items={items}
              selectedId={selectedId}
              onSelect={(factId) => show({ fact: factId })}
              hasMore={list.hasNextPage}
              loadingMore={list.isFetchingNextPage}
              onLoadMore={() => void list.fetchNextPage()}
            />
          )}
        </section>

        <div className={styles.detail}>
          {selectedId === undefined ? (
            <p className={styles.choose}>{t("review.detail.choose")}</p>
          ) : (
            <ReviewDetail
              query={item}
              flow={flow}
              onPrevious={previousId ? () => show({ fact: previousId }) : undefined}
              onNext={nextId ? () => show({ fact: nextId }) : undefined}
            />
          )}
        </div>
      </div>

      <ShortcutsHelp />
    </div>
  );
}
