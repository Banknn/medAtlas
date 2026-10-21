import { useTranslation } from "react-i18next";
import styles from "./RevisionNote.module.css";

/**
 * Which revision of its fact a mapping was made for (ADR-0020 D2). A mapping stays attached to the
 * revision it was made for: when a reviewer corrects the fact, the old mapping is kept, not moved
 * and not remade, so it is read as an earlier one. It is marked with a badge and a sentence, so a
 * mapping of old words is never taken for a mapping of the fact as it stands now. A mapping of a
 * corrected fact's current revision says that; one of an uncorrected fact says nothing.
 */
export function RevisionNote({ made, current }: { made: number; current: number }) {
  const { t } = useTranslation();
  if (made < current) {
    return (
      <p className={`${styles.note} ${styles.earlier}`} role="note">
        <EarlierRevisionBadge />
        {t("mappings.earlier.text", { made, current })}
      </p>
    );
  }
  if (made > 1) return <p className={styles.note}>{t("mappings.revision", { number: made })}</p>;
  return null;
}

/** The mark a list shows on a mapping made for words the fact has since been corrected away from. */
export function EarlierRevisionBadge() {
  const { t } = useTranslation();
  return <span className={styles.badge}>{t("mappings.earlier.badge")}</span>;
}
