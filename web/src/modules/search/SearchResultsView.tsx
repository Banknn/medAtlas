import { useTranslation } from "react-i18next";
import { Message } from "@/components/Message";
import { answerMode, isSemantic, type SearchMode, type SearchResults } from "./api";
import { FactHit } from "./FactHit";
import { PassageHit } from "./PassageHit";
import styles from "./SearchResultsView.module.css";

/**
 * The two lists of a search, never merged: the passages of the documents, and the facts. Each says
 * how many matched and whether it was cut, and says plainly when it is empty, because "no passage"
 * can mean the versions were never prepared for search. A match says the words are there; it says
 * nothing about whether the thing is present, absent, or true. A search by meaning says first what
 * compared the passages (a test-only fake that does not understand words, languages, or medicine),
 * that a similarity is not a probability, a measurement, or evidence, and how many passages in
 * scope are embedded and so were compared at all. A search by both methods says that it combined
 * two lists, and counts the passages the combination considered, which is not a count of matches.
 */
export function SearchResultsView({
  results,
  stale,
  mode = "keyword",
}: {
  results: SearchResults;
  stale: boolean;
  /** The mode that was asked for; it matters only to an answer with no passage in it. */
  mode?: SearchMode;
}) {
  const { t } = useTranslation();
  const { passages, facts } = results;
  const semantic = isSemantic(passages) ? passages : undefined;
  const hybrid = answerMode(passages, mode) === "hybrid";
  return (
    <div className={styles.results} aria-busy={stale} data-stale={stale ? "true" : undefined}>
      <p role="status" className={styles.summary}>
        {stale
          ? t("search.updating")
          : `${hybrid ? t("search.hybrid.count", { count: passages.total }) : t("search.passages.count", { count: passages.total })} · ${t("search.facts.count", { count: facts.total })}`}
      </p>

      <section aria-labelledby="search-passages" className={styles.section}>
        <h2 id="search-passages">{t("search.passages.heading")}</h2>
        <p className={styles.intro}>
          {hybrid
            ? t("search.passages.introHybrid")
            : semantic
              ? t("search.passages.introSemantic")
              : t("search.passages.intro")}
        </p>
        {semantic ? (
          <div className={styles.semantic}>
            <Message tone="info" announce={false}>
              {hybrid ? t("search.hybrid.notice") : t("search.semantic.notice")}
            </Message>
            <p>
              {t("search.semantic.embedder", {
                model: semantic.embedder.model,
                provider: semantic.embedder.provider,
              })}
              {semantic.test_only ? ` · ${t("search.semantic.testOnly")}` : ""}
            </p>
            <p>
              {t("search.semantic.coverage", {
                embedded: semantic.coverage.embedded,
                notEmbedded: semantic.coverage.not_embedded,
              })}{" "}
              {semantic.coverage.embedded === 0
                ? t(hybrid ? "search.hybrid.coverageNone" : "search.semantic.coverageNone")
                : semantic.coverage.not_embedded > 0
                  ? t(hybrid ? "search.hybrid.coverageMissing" : "search.semantic.coverageMissing")
                  : null}
            </p>
          </div>
        ) : null}
        {passages.truncated ? (
          <Message tone="info" announce={false}>
            {t(hybrid ? "search.hybrid.truncated" : "search.passages.truncated", {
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
          <p className={styles.none}>
            {hybrid
              ? t("search.passages.noneHybrid")
              : semantic
                ? t("search.passages.noneSemantic")
                : t("search.passages.none")}
          </p>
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
