import { useTranslation } from "react-i18next";
import { Message } from "@/components/Message";
import type { SearchResults } from "./api";
import { FactHit } from "./FactHit";
import { PassageHit } from "./PassageHit";
import styles from "./SearchResultsView.module.css";

/**
 * The two lists of a search, never merged: the passages of the documents, and the facts. Each says
 * how many matched and whether it was cut, and says plainly when it is empty, because "no passage"
 * can mean the versions were never prepared for search. A match says the words are there; it says
 * nothing about whether the thing is present, absent, or true.
 */
export function SearchResultsView({ results, stale }: { results: SearchResults; stale: boolean }) {
  const { t } = useTranslation();
  const { passages, facts } = results;
  return (
    <div className={styles.results} aria-busy={stale} data-stale={stale ? "true" : undefined}>
      <p role="status" className={styles.summary}>
        {stale
          ? t("search.updating")
          : `${t("search.passages.count", { count: passages.total })} · ${t("search.facts.count", { count: facts.total })}`}
      </p>

      <section aria-labelledby="search-passages" className={styles.section}>
        <h2 id="search-passages">{t("search.passages.heading")}</h2>
        <p className={styles.intro}>{t("search.passages.intro")}</p>
        {passages.truncated ? (
          <Message tone="info" announce={false}>
            {t("search.passages.truncated", {
              shown: passages.items.length,
              total: passages.total,
            })}
          </Message>
        ) : null}
        {passages.items.length > 0 ? (
          <ul className={styles.list}>
            {passages.items.map((hit) => (
              <PassageHit key={hit.chunk_id} hit={hit} />
            ))}
          </ul>
        ) : (
          <p className={styles.none}>{t("search.passages.none")}</p>
        )}
      </section>

      <section aria-labelledby="search-facts" className={styles.section}>
        <h2 id="search-facts">{t("search.facts.heading")}</h2>
        <p className={styles.intro}>{t("search.facts.intro")}</p>
        {facts.truncated ? (
          <Message tone="info" announce={false}>
            {t("search.facts.truncated", { shown: facts.items.length, total: facts.total })}
          </Message>
        ) : null}
        {facts.items.length > 0 ? (
          <ul className={styles.list}>
            {facts.items.map((hit) => (
              <FactHit key={hit.fact.id} hit={hit} />
            ))}
          </ul>
        ) : (
          <p className={styles.none}>{t("search.facts.none")}</p>
        )}
      </section>
    </div>
  );
}
