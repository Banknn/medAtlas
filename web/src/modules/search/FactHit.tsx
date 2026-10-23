import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { FactStatement } from "@/components/fact/FactStatement";
import { ProvenanceBadges } from "@/components/provenance/ProvenanceBadges";
import { formatNumber } from "@/core/format";
import type { FactHit as Hit } from "./api";
import styles from "./FactHit.module.css";
import { Marked } from "./Marked";

/**
 * A fact whose own words contain the words searched for, shown as every screen shows a fact: what it
 * says in the document's words, what the document says about it (a fact the document says is absent
 * or about a relative is shown as such, whatever matched), and its origin, its verification, and its
 * certainty. Under it, the words of the fact that matched, marked, and one step away why. A match is
 * on the fact's current words only; the model's original, if a reviewer corrected it, is in its history.
 */
export function FactHit({ hit }: { hit: Hit }) {
  const { t } = useTranslation();
  const { fact, document } = hit;
  return (
    <li className={styles.hit}>
      <FactStatement fact={fact} />
      <ProvenanceBadges
        origin={fact.origin}
        verification={fact.verification_state}
        certainty={fact.certainty}
      />
      {hit.matched_fields.length > 0 ? (
        <div className={styles.matched}>
          <p className={styles.matchedLabel}>{t("search.hit.matchedIn")}</p>
          <ul className={styles.fields}>
            {hit.matched_fields.map((match) => (
              <li key={match.field}>
                <span className={styles.field}>{t(`search.hit.fields.${match.field}`)}</span>
                {": "}
                <span dir="auto">
                  <Marked text={match.text} ranges={match.highlights} />
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <p className={styles.links}>
        <Link to={`/documents/${document.document_id}/versions/${document.version_id}`}>
          {t("timeline.entry.openDocument")}
        </Link>
        <span className={styles.file} dir="auto">
          {t("search.hit.from", { file: document.file_name })}
        </span>
        <Link to={`/review?fact=${fact.id}&state=${fact.verification_state}`}>
          {t("facts.reviewLink")}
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
