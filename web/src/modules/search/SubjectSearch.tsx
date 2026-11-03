import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";
import { Button, buttonClassName } from "@/components/Button";
import { Field } from "@/components/forms/Field";
import { SearchIcon } from "@/components/icons";
import { Message } from "@/components/Message";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { ProblemError } from "@/core/api/problem";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import { isSemantic } from "./api";
import {
  filtersFromParams,
  isNarrowed,
  NO_FILTERS,
  paramsFromFilters,
  queryFromFilters,
  rangeIsInverted,
  type SearchFilters,
} from "./filters";
import { useSearch } from "./hooks";
import { SearchFiltersRow } from "./SearchFiltersRow";
import { SearchModeChoice } from "./SearchModeChoice";
import { SearchResultsView } from "./SearchResultsView";
import styles from "./SubjectSearch.module.css";

/**
 * Search inside one subject: the words to look for, the filters under them, and the two lists of
 * what was found. Everything the search is asked is kept in the address, so a search can be shared
 * and the back button works. A search is made when the words are sent, and again whenever a filter
 * changes; while a changed search loads, the previous answer stays on screen, dimmed.
 *
 * It is always inside the subject named: there is no search across subjects. A match says the words
 * are there. Nothing here says that anything is so, and nothing here is advice. The mode chooses
 * how passages are found, by words or by the likeness of character patterns, and the hint under the
 * words says what the mode in use does and does not do.
 */
export function SubjectSearch({ subjectId }: { subjectId: string }) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const [params, setParams] = useSearchParams();
  const filters = filtersFromParams(params);
  const [draft, setDraft] = useState(filters.q);
  // A range that ends before it starts is not sent; the filter row says why.
  const applied: SearchFilters = rangeIsInverted(filters)
    ? { ...filters, from: "", to: "" }
    : filters;
  const search = useSearch(subjectId, queryFromFilters(applied));
  const asked = applied.q.trim() !== "";

  /** Change the filters from the newest address, so two quick changes both count. */
  function change(update: (current: SearchFilters) => SearchFilters, push = false) {
    setParams((current) => paramsFromFilters(update(filtersFromParams(current))), {
      replace: !push,
    });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    change((current) => ({ ...current, q: draft.trim() }), true);
  }

  const data = search.data;
  const refused = search.error instanceof ProblemError && search.error.status === 422;
  // An embedder that cannot answer is a problem to retry, and it has its own wording.
  const embedderDown =
    search.error instanceof ProblemError && search.error.code === "embedder_unavailable";
  // A search by meaning explains an empty answer by its coverage, so it never uses the plain one.
  const empty =
    data !== undefined &&
    !isSemantic(data.passages) &&
    data.passages.total === 0 &&
    data.facts.total === 0;

  return (
    <div className={styles.search}>
      <search>
        <form className={styles.form} onSubmit={submit}>
          <Field
            label={t("search.form.label")}
            hint={
              applied.mode === "hybrid"
                ? t("search.form.hintHybrid")
                : applied.mode === "semantic"
                  ? t("search.form.hintSemantic")
                  : t("search.form.hint")
            }
          >
            {(control) => (
              <div className={styles.row}>
                <input
                  {...control}
                  type="search"
                  value={draft}
                  maxLength={200}
                  placeholder={t("search.form.placeholder")}
                  onChange={(event) => setDraft(event.target.value)}
                />
                <Button
                  type="submit"
                  variant="primary"
                  icon={<SearchIcon />}
                  disabled={search.isFetching && asked}
                >
                  {search.isFetching && asked
                    ? t("search.form.searching")
                    : t("search.form.submit")}
                </Button>
              </div>
            )}
          </Field>
        </form>
      </search>

      <SearchModeChoice
        mode={filters.mode}
        onChange={(mode) => change((current) => ({ ...current, mode }), true)}
      />

      <SearchFiltersRow
        filters={filters}
        onChange={(update) => change(update)}
        onClear={() => change((current) => ({ ...NO_FILTERS, q: current.q }))}
      />

      {!asked ? (
        <EmptyState title={t("search.start.title")} description={t("search.start.description")} />
      ) : search.isPending ? (
        <LoadingState label={t("search.loading")} />
      ) : search.isError ? (
        refused ? (
          <Message tone="error">{errorMessage(search.error)}</Message>
        ) : (
          <ErrorState
            message={embedderDown ? errorMessage(search.error) : t("search.error")}
            onRetry={() => void search.refetch()}
          />
        )
      ) : empty ? (
        <EmptyState
          title={t("search.empty.title")}
          description={
            isNarrowed(applied) ? t("search.empty.filtered") : t("search.empty.description")
          }
          action={
            isNarrowed(applied) ? (
              <button
                type="button"
                className={buttonClassName("secondary")}
                onClick={() => change((current) => ({ ...NO_FILTERS, q: current.q }))}
              >
                {t("search.filters.clear")}
              </button>
            ) : undefined
          }
        />
      ) : data ? (
        <SearchResultsView results={data} stale={search.isPlaceholderData} mode={applied.mode} />
      ) : null}
    </div>
  );
}
