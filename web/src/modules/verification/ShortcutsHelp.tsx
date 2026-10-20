import { useTranslation } from "react-i18next";
import styles from "./ShortcutsHelp.module.css";

const SHORTCUTS = [
  ["J", "next"],
  ["K", "previous"],
  ["V", "verify"],
  ["C", "correct"],
  ["R", "reject"],
  ["O", "reopen"],
] as const;

/** The single-key shortcuts, listed where a reviewer can find them. Every action also has a button. */
export function ShortcutsHelp() {
  const { t } = useTranslation();
  return (
    <details className={styles.help}>
      <summary className={styles.summary}>{t("review.shortcuts.heading")}</summary>
      <p className={styles.intro}>{t("review.shortcuts.intro")}</p>
      <dl className={styles.list}>
        {SHORTCUTS.map(([key, action]) => (
          <div key={key}>
            <dt>
              <kbd>{key}</kbd>
            </dt>
            <dd>{t(`review.shortcuts.${action}`)}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
