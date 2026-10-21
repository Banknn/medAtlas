import { useTranslation } from "react-i18next";
import { NavLink } from "react-router";
import styles from "./TerminologyNav.module.css";

/** The two pages of terminology: what is loaded, and the mappings waiting for a person's decision. */
export function TerminologyNav() {
  const { t } = useTranslation();
  return (
    <nav aria-label={t("terminology.nav.label")} className={styles.nav}>
      <NavLink to="/terminology" end className={styles.link}>
        {t("terminology.nav.concepts")}
      </NavLink>
      <NavLink to="/terminology/review" className={styles.link}>
        {t("terminology.nav.review")}
      </NavLink>
    </nav>
  );
}
