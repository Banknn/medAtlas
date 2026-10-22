import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { FactStatement } from "@/components/fact/FactStatement";
import { HistoryList } from "@/components/fact/HistoryList";
import { TemporalLine } from "@/components/fact/TemporalLine";
import type { Fact } from "@/components/fact/types";
import { ProvenanceBadges } from "@/components/provenance/ProvenanceBadges";
import { formatDateTime } from "@/core/format";
import type { FactProvenance } from "./api";
import { EvidenceList } from "./EvidenceList";
import styles from "./ProvenanceView.module.css";
import { RunList } from "./RunList";

const SECTIONS = ["fact", "document", "evidence", "runs", "history"] as const;

/**
 * A fact's whole history on one page, in the order a reader asks the questions: what does it say
 * and who has looked at it, which document is it from, what in the document supports it, how was it
 * found, and what did people decide. Every part is read from the record, none of it is changed here,
 * and nothing is concluded: the page never says the fact is true, only what was recorded about it.
 */
export function ProvenanceView({ provenance }: { provenance: FactProvenance }) {
  const { t } = useTranslation();
  const fact: Fact = provenance.fact;
  const { document } = provenance;

  return (
    <div className={styles.view}>
      <nav aria-label={t("explorer.contents")} className={styles.contents}>
        <ul>
          {SECTIONS.map((section) => (
            <li key={section}>
              <a href={`#explorer-${section}`}>{t(`explorer.jump.${section}`)}</a>
            </li>
          ))}
        </ul>
      </nav>

      <section
        id="explorer-fact"
        aria-labelledby="explorer-fact-heading"
        className={styles.section}
      >
        <h2 id="explorer-fact-heading">{t("explorer.fact.heading")}</h2>
        <FactStatement fact={fact} />
        <ProvenanceBadges
          origin={fact.origin}
          verification={fact.verification_state}
          certainty={fact.certainty}
        />
        {fact.fact_type !== "condition" ? <TemporalLine temporal={fact.temporal} /> : null}
        <h3 className={styles.minor}>{t("explorer.fact.legendHeading")}</h3>
        <ul className={styles.legend}>
          <li>{t(`provenance.legend.${fact.origin}`)}</li>
          <li>{t(`provenance.legend.${fact.verification_state}`)}</li>
          <li>{t(`provenance.legend.${fact.certainty}`)}</li>
        </ul>
        <p>
          <Link to={`/review?fact=${fact.id}&state=${fact.verification_state}`}>
            {t("facts.reviewLink")}
          </Link>
        </p>
      </section>

      <section
        id="explorer-document"
        aria-labelledby="explorer-document-heading"
        className={styles.section}
      >
        <h2 id="explorer-document-heading">{t("explorer.document.heading")}</h2>
        <dl className={styles.rows}>
          <div>
            <dt>{t("explorer.document.file")}</dt>
            <dd dir="auto">{document.file_name}</dd>
          </div>
          <div>
            <dt>{t("explorer.document.version")}</dt>
            <dd>{document.version_number}</dd>
          </div>
          <div>
            <dt>{t("explorer.document.type")}</dt>
            <dd>{t(`documents.type.${document.document_type}`)}</dd>
          </div>
          <div>
            <dt>{t("explorer.document.added")}</dt>
            <dd>
              <time dateTime={document.ingested_at}>{formatDateTime(document.ingested_at)}</time>
            </dd>
          </div>
          <div>
            <dt>{t("explorer.document.hash")}</dt>
            <dd>
              <code className={styles.hash}>{document.content_hash}</code>
              <span className={styles.hint}>{t("explorer.document.hashHint")}</span>
            </dd>
          </div>
        </dl>
        <p>
          <Link to={`/documents/${document.document_id}/versions/${document.version_id}`}>
            {t("explorer.document.open")}
          </Link>
        </p>
      </section>

      <section
        id="explorer-evidence"
        aria-labelledby="explorer-evidence-heading"
        className={styles.section}
      >
        <h2 id="explorer-evidence-heading">{t("explorer.evidence.heading")}</h2>
        <p className={styles.intro}>{t("explorer.evidence.intro")}</p>
        <EvidenceList fact={fact} runs={provenance.runs} />
      </section>

      <section
        id="explorer-runs"
        aria-labelledby="explorer-runs-heading"
        className={styles.section}
      >
        <h2 id="explorer-runs-heading">{t("explorer.runs.heading")}</h2>
        <p className={styles.intro}>{t("explorer.runs.intro")}</p>
        <RunList runs={provenance.runs} />
      </section>

      <section
        id="explorer-history"
        aria-labelledby="explorer-history-heading"
        className={styles.section}
      >
        <h2 id="explorer-history-heading">{t("explorer.history.heading")}</h2>
        <HistoryList
          decisions={provenance.history.decisions}
          revisions={provenance.history.revisions}
          headingLevel={3}
        />
      </section>
    </div>
  );
}
