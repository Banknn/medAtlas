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
 */
export function PassageHit({ hit }: { hit: Passage }) {
  const { t } = useTranslation();
  const { document } = hit;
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
        <Marked text={hit.text} ranges={hit.highlights} />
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
        <p>{t("search.hit.method")}</p>
        <p>
          {t("search.hit.score", { score: formatNumber(hit.score, { maximumFractionDigits: 3 }) })}
        </p>
        {hit.matched_terms.length > 0 ? (
          <p>
            {t("search.hit.terms")}: <span dir="auto">{hit.matched_terms.join(", ")}</span>
          </p>
        ) : null}
      </details>
    </li>
  );
}
