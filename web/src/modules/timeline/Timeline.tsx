import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";
import { buttonClassName } from "@/components/Button";
import { Message } from "@/components/Message";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import {
  filtersFromParams,
  isNarrowed,
  NO_FILTERS,
  paramsFromFilters,
  queryFromFilters,
  type TimelineFilters,
} from "./filters";
import { useTimeline } from "./hooks";
import styles from "./Timeline.module.css";
import { TimelineChart } from "./TimelineChart";
import { entryId } from "./TimelineEntry";
import { rangeIsInverted, TimelineFiltersRow } from "./TimelineFilters";
import { TimelineList } from "./TimelineList";

/**
 * A subject's timeline: the filters in one row, a count that says how much matched (and whether the list
 * was cut), the overview of the dated facts, and the list of every fact in words. The filters are kept
 * in the address. While a changed filter loads, the previous answer stays on screen, dimmed.
 *
 * The order shows when documents state that things happened. Nothing here says one fact caused or
 * explains another, and nothing here is advice.
 */
export function Timeline({ subjectId }: { subjectId: string }) {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  // The filters are held here and written to the address, which only says where they started. The
  // ref is the newest value, so two changes made before the screen has redrawn both count.
  const [filters, setFilters] = useState<TimelineFilters>(() => filtersFromParams(params));
  const latestFilters = useRef(filters);
  // A range that ends before it starts is not sent; the filter row says why.
  const applied: TimelineFilters = rangeIsInverted(filters)
    ? { ...filters, from: "", to: "" }
    : filters;
  const timeline = useTimeline(subjectId, queryFromFilters(applied));
  const [pointedId, setPointedId] = useState<string>();
  const [focusedId, setFocusedId] = useState<string>();
  const activeId = pointedId ?? focusedId;

  /** Change the filters from the newest ones, show them, and keep the address in step. */
  function change(update: (current: TimelineFilters) => TimelineFilters) {
    const next = update(latestFilters.current);
    latestFilters.current = next;
    setFilters(next);
    setParams(paramsFromFilters(next), { replace: true });
  }

  /** A mark was pressed: move to its entry in the list, the way to read it with a keyboard. */
  function chooseMark(id: string) {
    const entry = document.getElementById(entryId(id));
    entry?.scrollIntoView({ block: "nearest" });
    entry?.focus();
  }

  const data = timeline.data;
  const stale = timeline.isPlaceholderData;

  return (
    <div className={styles.timeline}>
      <TimelineFiltersRow filters={filters} onChange={change} />

      {timeline.isPending ? (
        <LoadingState label={t("timeline.loading")} />
      ) : timeline.isError ? (
        <ErrorState message={t("timeline.error")} onRetry={() => void timeline.refetch()} />
      ) : data && data.items.length === 0 ? (
        isNarrowed(applied) ? (
          <EmptyState
            title={t("timeline.emptyFiltered.title")}
            description={t("timeline.emptyFiltered.description")}
            action={
              <button
                type="button"
                className={buttonClassName("secondary")}
                onClick={() => change(() => NO_FILTERS)}
              >
                {t("timeline.clear")}
              </button>
            }
          />
        ) : (
          <EmptyState
            title={t("timeline.empty.title")}
            description={t("timeline.empty.description")}
            action={
              <Link className={buttonClassName("secondary")} to={`/subjects/${subjectId}`}>
                {t("timeline.empty.action")}
              </Link>
            }
          />
        )
      ) : data ? (
        <div className={styles.results} aria-busy={stale} data-stale={stale ? "true" : undefined}>
          <p role="status" className={styles.summary}>
            {stale ? t("timeline.updating") : t("timeline.summary", { count: data.total })}
          </p>
          {data.truncated ? (
            <Message tone="info" announce={false}>
              {t("timeline.truncated", { shown: data.items.length, total: data.total })}
            </Message>
          ) : null}
          <TimelineChart
            items={data.items}
            range={{ from: applied.from, to: applied.to }}
            activeId={activeId}
            onPoint={setPointedId}
            onChoose={chooseMark}
          />
          <TimelineList
            items={data.items}
            rangeChosen={applied.from !== "" || applied.to !== ""}
            activeId={activeId}
            onActivate={setFocusedId}
          />
        </div>
      ) : null}
    </div>
  );
}
