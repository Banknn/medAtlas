import { useTranslation } from "react-i18next";
import { splitAtCodePoints } from "./codePoints";
import styles from "./SourcePassage.module.css";
import type { FactEvidence } from "./types";

/**
 * The paragraph a fact points at, with the cited words marked in place. The words come from the
 * document itself (the backend found them; a model never gives a position), so what is marked is
 * exactly what the evidence says. Text is shown as written and always as text, never as markup.
 */
export function SourcePassage({ evidence }: { evidence: FactEvidence }) {
  const { t } = useTranslation();
  const { before, match, after } = splitAtCodePoints(
    evidence.segment_text,
    evidence.start_offset,
    evidence.end_offset,
  );
  return (
    <figure className={styles.passage}>
      <figcaption className={styles.location}>
        {t("facts.location", { path: evidence.segment_path })}
      </figcaption>
      <p className={styles.text} dir="auto">
        {before}
        {match ? <mark className={styles.mark}>{match}</mark> : null}
        {after}
      </p>
    </figure>
  );
}
