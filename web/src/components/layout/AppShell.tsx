import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, Outlet } from "react-router";
import {
  BookIcon,
  DocumentIcon,
  LayersIcon,
  MenuIcon,
  PeopleIcon,
  PulseIcon,
  ReviewIcon,
  ShieldIcon,
} from "../icons";
import { SyntheticMarker } from "../SyntheticMarker";
import styles from "./AppShell.module.css";
import { LanguageSwitcher } from "./LanguageSwitcher";
import { LogoMark } from "./LogoMark";

/**
 * Page frame: skip link, the navigation (a side bar on wide screens, a menu on narrow ones), the main
 * content, and the research-use notice. A side bar rather than a top bar, because the app will grow
 * to many sections (see the roadmap) and a row of links across the top cannot hold them.
 */
export function AppShell() {
  const { t } = useTranslation();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);

  // Escape closes the menu and returns focus to its button. Listened for only while it is open.
  useEffect(() => {
    if (!menuOpen) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMenuOpen(false);
        menuButton.current?.focus();
      }
    };
    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, [menuOpen]);

  const link = (to: string, label: string, icon: React.ReactNode, end = false) => (
    <li>
      <NavLink to={to} end={end} className={styles.navLink} onClick={() => setMenuOpen(false)}>
        {icon}
        {label}
      </NavLink>
    </li>
  );

  return (
    <div className={styles.shell}>
      <a className={styles.skipLink} href="#main">
        {t("shell.skipToContent")}
      </a>
      <header className={styles.header}>
        <div className={styles.top}>
          <div className={styles.brandGroup}>
            <span className={styles.brand}>
              <LogoMark />
              {t("app.name")}
            </span>
            {/* Always visible: nothing in this system may be real patient data. */}
            <SyntheticMarker sweep>{t("shell.syntheticBadge")}</SyntheticMarker>
          </div>
          <button
            ref={menuButton}
            type="button"
            className={styles.menuButton}
            aria-expanded={menuOpen}
            aria-controls="primary-menu"
            onClick={() => setMenuOpen((open) => !open)}
          >
            <MenuIcon />
            {t("shell.menu")}
          </button>
        </div>
        <div id="primary-menu" className={styles.panel} data-open={menuOpen}>
          <nav aria-label={t("shell.primaryNavigation")}>
            <ul className={styles.nav}>
              {link("/documents", t("nav.documents"), <DocumentIcon />)}
              {link("/review", t("nav.review"), <ReviewIcon />)}
              {link("/terminology", t("nav.terminology"), <BookIcon />)}
              {link("/subjects", t("nav.subjects"), <PeopleIcon />)}
              {link("/synthetic", t("nav.synthetic"), <LayersIcon />)}
              {link("/data-health", t("nav.dataHealth"), <ShieldIcon />)}
              {link("/", t("nav.status"), <PulseIcon />, true)}
            </ul>
          </nav>
          <div className={styles.switcher}>
            <LanguageSwitcher />
          </div>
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
