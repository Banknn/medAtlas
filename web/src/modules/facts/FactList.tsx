import { useTranslation } from "react-i18next";
import type { Fact } from "./api";
import { FactItem } from "./FactItem";
import styles from "./FactList.module.css";

/** The facts of a version, in the order they were extracted. A real list, one entry per fact. */
export function FactList({ facts }: { facts: readonly Fact[] }) {
  const { t } = useTranslation();
  return (
    <ul className={styles.list} aria-label={t("facts.caption")}>
      {facts.map((fact) => (
        <FactItem key={fact.id} fact={fact} />
      ))}
    </ul>
  );
}
