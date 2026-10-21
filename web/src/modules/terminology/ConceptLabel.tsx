import { useTranslation } from "react-i18next";
import type { Concept } from "./api";
import styles from "./ConceptLabel.module.css";
import { SystemKind } from "./MappingBadges";

/**
 * A concept as a person needs to read it: its name, its code, and the coding system it belongs to
 * with the version and whether that system stands for a standard or is a local sample. The name is
 * the concept's, never the fact's: the fact's own words are always shown beside it, not replaced.
 */
export function ConceptLabel({ concept }: { concept: Concept }) {
  const { t } = useTranslation();
  return (
    <span className={styles.concept}>
      <span className={styles.name} dir="auto">
        {concept.display}
      </span>
      <span className={styles.meta}>
        <code className={styles.code}>{concept.code}</code>
        <span>
          {t("terminology.system", { name: concept.system.code, version: concept.system.version })}
        </span>
        <SystemKind kind={concept.system.kind} />
      </span>
    </span>
  );
}
