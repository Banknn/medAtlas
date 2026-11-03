import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { formatNumber, formatPartialDate } from "@/core/format";
import type { PassageHit as Passage } from "./api";
import { Marked } from "./Marked";
import styles from "./PassageHit.module.css";

/**
 * A piece of a document's own text that contains the words searched for, exactly as written, with the
 * words that matched marked. It says which document and version it is in and where (the segment's
 * path), and one step away why it matched: how it was found, how well, and which words. The link
 * opens the document at this passage. A match says the words are there, not that anything is so.
 * A passage found by meaning marks no words, since none found it; it shows a similarity and says
 * that the number is not a probability, a measurement, or evidence. A passage of a search by both
 * methods shows its combined score and which method placed it, at which rank and with which score
 * of its own; it has marked words only if the keyword method placed it.
 */
export function PassageHit({ hit }: { hit: Passage }) {
  const { t } = useTranslation();
  const { document } = hit;
  const bySimilarity = hit.method === "semantic";
  // Only a hit that carries the fields has words to mark: a hybrid hit placed by meaning alone has none.
  const words = "highlights" in hit ? hit : undefined;
  return (
    <li className={styles.hit}>
      <p className={styles.where}>
        <span dir="auto">{t("search.hit.from", { file: document.file_name })}</span>
        <span>{t("search.hit.version", { number: document.version_number })}</span>
        <span className={styles.path}>{t("search.hit.location", { path: hit.segment_path })}</span>
        {document.document_date ? (
          <span>
            {t("search.hit.documentDate", { date: formatPartialDate(document.document_date) })}
          </span>
        ) : null}
      </p>
      <p className={styles.text} dir="auto">
        <Marked text={hit.text} ranges={words?.highlights ?? []} />
      </p>
      <p className={styles.links}>
        <Link
          to={`/documents/${document.document_id}/versions/${document.version_id}?segment=${encodeURIComponent(hit.segment_path)}`}
        >
          {t("search.hit.open")}
        </Link>
      </p>
      <details className={styles.why}>
        <summary>{t("search.hit.why")}</summary>
        {hit.method === "hybrid" ? (
          <>
            <p>{t("search.hit.methodHybrid")}</p>
            <p>
              {t("search.hit.fused", {
                score: formatNumber(hit.score, {
                  minimumFractionDigits: 9,
                  maximumFractionDigits: 9,
                }),
              })}
            </p>
            <p>{t("search.hit.contributions")}:</p>
            <ul>
              {hit.contributions.map((part) => (
                <li key={part.method}>
                  {t(`search.hit.contribution.${part.method}`, {
                    rank: part.rank,
                    score: formatNumber(
                      part.score,
                      part.method === "semantic"
                        ? { minimumFractionDigits: 6, maximumFractionDigits: 6 }
                        : { maximumFractionDigits: 3 },
                    ),
                  })}
                </li>
              ))}
            </ul>
          </>
        ) : (
          <>
            <p>{bySimilarity ? t("search.hit.methodSemantic") : t("search.hit.method")}</p>
            <p>
              {bySimilarity
                ? t("search.hit.similarity", {
                    score: formatNumber(hit.score, {
                      minimumFractionDigits: 6,
                      maximumFractionDigits: 6,
                    }),
                  })
                : t("search.hit.score", {
                    score: formatNumber(hit.score, { maximumFractionDigits: 3 }),
                  })}
            </p>
          </>
        )}
        {words && words.matched_terms.length > 0 ? (
          <p>
            {t("search.hit.terms")}: <span dir="auto">{words.matched_terms.join(", ")}</span>
          </p>
        ) : null}
      </details>
    </li>
  );
}
