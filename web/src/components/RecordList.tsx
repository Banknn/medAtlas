import type { CSSProperties, ReactNode } from "react";
import styles from "./RecordList.module.css";

interface RecordListProps {
  /** Names the list for assistive technology. */
  label: string;
  /** The visible column headings, in order, for wide screens. */
  columns: string[];
  /** The CSS `grid-template-columns` for the rows and the heading, for wide screens. */
  template: string;
  children: ReactNode;
}

/**
 * A list of records laid out in columns on wide screens and folded under each record's name on narrow
 * ones, so it never needs to scroll sideways. It is a real list, and each value carries its column
 * name for assistive technology, so nothing is lost by dropping the visual column headings.
 */
export function RecordList({ label, columns, template, children }: RecordListProps) {
  return (
    <div className={styles.box} style={{ "--columns": template } as CSSProperties}>
      <div className={styles.head} aria-hidden="true">
        {columns.map((column) => (
          <span key={column}>{column}</span>
        ))}
      </div>
      <ul className={styles.list} aria-label={label}>
        {children}
      </ul>
    </div>
  );
}

/** One record: its name or title (`primary`), then its other values as `RecordCell`s. */
export function RecordRow({ primary, children }: { primary: ReactNode; children: ReactNode }) {
  return (
    <li className={styles.row}>
      <div className={styles.primary}>{primary}</div>
      <div className={styles.meta}>{children}</div>
    </li>
  );
}

/** One value of a record, with the name of its column read out before it. */
export function RecordCell({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className={styles.cell}>
      <span className="visually-hidden">{label}: </span>
      {children}
    </div>
  );
}
