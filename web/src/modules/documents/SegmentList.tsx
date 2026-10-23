import { createElement, useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import type { Segment } from "./api";
import styles from "./SegmentList.module.css";

/** How deep a segment is, from its path: `p2` is 1, `s1/p3` is 2, `s1/s2/p1` is 3. */
function depthOf(segment: Segment): number {
  return segment.path.split("/").length;
}

/**
 * The text of a parsed document in reading order. A section is a heading and a paragraph is a block
 * of text, indented by how deeply it is nested. Text is shown as written (line breaks kept) and is
 * always rendered as text, never as markup, so a document cannot inject anything into the page.
 * Each segment shows its location in the document, which is what a passage is later cited by.
 *
 * `focusPath` names a segment to bring into view and mark (a link from a search). It is moved to
 * once, when that segment is on the page, and the mark says why it is marked in words, not colour.
 */
export function SegmentList({
  segments,
  focusPath,
}: {
  segments: readonly Segment[];
  focusPath?: string | undefined;
}) {
  const { t } = useTranslation();
  const focused = useRef<HTMLDivElement>(null);
  const present = focusPath !== undefined && segments.some((s) => s.path === focusPath);
  // biome-ignore lint/correctness/useExhaustiveDependencies: move once per named segment, when it appears
  useEffect(() => {
    if (!present) return;
    focused.current?.scrollIntoView({ block: "center" });
    focused.current?.focus({ preventScroll: true });
  }, [present, focusPath]);
  return (
    <article className={styles.text} aria-label={t("viewer.segmentsCaption")}>
      {segments.map((segment) => {
        const depth = depthOf(segment);
        const isFocus = segment.path === focusPath;
        const style = { "--depth": depth - 1 } as React.CSSProperties;
        return (
          <div
            key={segment.id}
            id={`segment-${segment.path}`}
            ref={isFocus ? focused : undefined}
            tabIndex={isFocus ? -1 : undefined}
            data-focused={isFocus ? "true" : undefined}
            className={styles.segment}
            style={style}
          >
            <span className={styles.path} aria-hidden="true">
              {segment.path}
            </span>
            {isFocus ? <span className={styles.found}>{t("viewer.foundHere")}</span> : null}
            {segment.kind === "section" ? (
              // The page's own headings are levels 1 and 2, so a document's sections start at 3.
              createElement(
                `h${Math.min(depth + 2, 6)}`,
                { className: styles.heading, dir: "auto" },
                segment.text,
              )
            ) : (
              <p className={styles.paragraph} dir="auto">
                {segment.text}
              </p>
            )}
          </div>
        );
      })}
    </article>
  );
}
