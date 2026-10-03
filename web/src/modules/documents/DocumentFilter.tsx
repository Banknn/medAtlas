import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import type { SubjectState } from "./api";
import styles from "./DocumentFilter.module.css";

/** Links that show all documents, only unassigned ones, or only assigned ones. */
export function DocumentFilter({ value }: { value: SubjectState | undefined }) {
  const { t } = useTranslation();
  const options = [
    { state: undefined, to: "/documents", label: t("documents.filter.all") },
    {
      state: "unassigned",
      to: "/documents?state=unassigned",
      label: t("documents.filter.unassigned"),
    },
    { state: "assigned", to: "/documents?state=assigned", label: t("documents.filter.assigned") },
  ] as const;
  return (
    <nav aria-label={t("documents.filter.label")}>
      <ul className={styles.filter}>
        {options.map((option) => (
          <li key={option.to}>
            <Link
              to={option.to}
              className={styles.link}
              aria-current={option.state === value ? "page" : undefined}
            >
              {option.label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
