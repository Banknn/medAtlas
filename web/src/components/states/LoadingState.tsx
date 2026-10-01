import { useTranslation } from "react-i18next";
import styles from "./states.module.css";

/** Announced politely to screen readers; the spinner itself is decorative. */
export function LoadingState({ label }: { label?: string }) {
  const { t } = useTranslation();
  return (
    <div role="status" className={`${styles.state} ${styles.loading}`}>
      <span className={styles.spinner} aria-hidden="true" />
      <span>{label ?? t("states.loading")}</span>
    </div>
  );
}
