import type { ReactNode } from "react";
import styles from "./StatusIndicator.module.css";

export type StatusTone = "positive" | "critical";

/** A state shown with both an icon and text, so meaning never depends on colour alone. */
export function StatusIndicator({ tone, children }: { tone: StatusTone; children: ReactNode }) {
  return (
    <span className={`${styles.indicator} ${styles[tone]}`}>
      <svg aria-hidden="true" viewBox="0 0 16 16" width="16" height="16" className={styles.icon}>
        {tone === "positive" ? (
          <path
            d="m3.5 8.5 3 3 6-7"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        ) : (
          <path
            d="m4 4 8 8m0-8-8 8"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
          />
        )}
      </svg>
      {children}
    </span>
  );
}
