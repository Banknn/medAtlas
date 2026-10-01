import { useTranslation } from "react-i18next";
import { NavLink, Outlet } from "react-router";
import styles from "./AppShell.module.css";

/** Page frame: skip link, header with navigation, main content, and the research-use notice. */
export function AppShell() {
  const { t } = useTranslation();
  return (
    <div className={styles.shell}>
      <a className={styles.skipLink} href="#main">
        {t("shell.skipToContent")}
      </a>
      <header className={styles.header}>
        <div className={styles.headerInner}>
          <span className={styles.brand}>{t("app.name")}</span>
          <nav aria-label={t("shell.primaryNavigation")}>
            <ul className={styles.nav}>
              <li>
                <NavLink to="/" end className={styles.navLink}>
                  {t("nav.status")}
                </NavLink>
              </li>
            </ul>
          </nav>
        </div>
      </header>
      <main id="main" tabIndex={-1} className={styles.main}>
        <Outlet />
      </main>
      <footer className={styles.footer}>
        <p className={styles.notice}>{t("shell.researchNotice")}</p>
      </footer>
    </div>
  );
}
