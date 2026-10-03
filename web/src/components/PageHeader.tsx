import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { ChevronIcon } from "./icons";
import styles from "./PageHeader.module.css";

interface PageHeaderProps {
  title: string;
  intro?: string;
  /** A link back to the list this page belongs to. */
  back?: { to: string; label: string };
  /** The page's main action(s), shown beside the title so they never need to be hunted for. */
  actions?: ReactNode;
  children?: ReactNode;
}

/** The page's title (also the browser tab title), an optional way back, an introduction, and actions. */
export function PageHeader({ title, intro, back, actions, children }: PageHeaderProps) {
  const { t } = useTranslation();
  return (
    <header className={styles.header}>
      <title>{`${title} · ${t("app.name")}`}</title>
      <div className={styles.heading}>
        {back ? (
          <Link to={back.to} className={styles.back}>
            <ChevronIcon width={16} height={16} className={styles.backIcon} />
            {back.label}
          </Link>
        ) : null}
        <h1>{title}</h1>
        {intro ? <p className={styles.intro}>{intro}</p> : null}
      </div>
      {actions ? <div className={styles.actions}>{actions}</div> : null}
      {children}
    </header>
  );
}
