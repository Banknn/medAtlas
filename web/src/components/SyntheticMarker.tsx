import type { ReactNode } from "react";
import styles from "./SyntheticMarker.module.css";

/**
 * "This is synthetic": the one thing in the interface drawn with a marker-pen highlight, so it is the
 * first thing seen and cannot be mistaken for decoration. With `sweep`, the highlight is drawn once
 * when the page loads (and not at all for people who ask for reduced motion).
 */
export function SyntheticMarker({
  children,
  sweep = false,
}: {
  children: ReactNode;
  sweep?: boolean;
}) {
  return (
    <span className={[styles.marker, sweep ? styles.sweep : undefined].filter(Boolean).join(" ")}>
      {children}
    </span>
  );
}
