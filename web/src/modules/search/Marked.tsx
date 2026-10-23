import { Fragment } from "react";
import type { Range } from "./api";
import styles from "./Marked.module.css";

export interface Piece {
  text: string;
  marked: boolean;
}

/**
 * Cut `text` into pieces, marking the ranges given. Ranges count Unicode code points (the unit the API
 * uses; see `components/fact/codePoints.ts`), so a character outside the Basic Multilingual Plane is
 * one position, not two. Ranges are put in order and joined where they touch or overlap; an empty or
 * out-of-range one is clamped or dropped, so a stale range shows plain text rather than failing.
 */
export function splitByRanges(text: string, ranges: readonly Range[]): Piece[] {
  const points = Array.from(text);
  const clean = ranges
    .map((r) => ({
      start: Math.min(Math.max(0, r.start), points.length),
      end: Math.min(Math.max(0, r.end), points.length),
    }))
    .filter((r) => r.end > r.start)
    .sort((a, b) => a.start - b.start || a.end - b.end);
  const joined: { start: number; end: number }[] = [];
  for (const r of clean) {
    const last = joined[joined.length - 1];
    if (last && r.start <= last.end) last.end = Math.max(last.end, r.end);
    else joined.push({ ...r });
  }
  const pieces: Piece[] = [];
  let at = 0;
  for (const r of joined) {
    if (r.start > at) pieces.push({ text: points.slice(at, r.start).join(""), marked: false });
    pieces.push({ text: points.slice(r.start, r.end).join(""), marked: true });
    at = r.end;
  }
  if (at < points.length) pieces.push({ text: points.slice(at).join(""), marked: false });
  return pieces;
}

/**
 * Text with the words that matched marked. The text is document content, so it is rendered only as
 * text nodes (React escapes them) and the marks are `<mark>` elements built here: no markup that
 * came from the server or the document is ever interpreted.
 */
export function Marked({ text, ranges }: { text: string; ranges: readonly Range[] }) {
  return (
    <>
      {splitByRanges(text, ranges).map((piece, index) =>
        piece.marked ? (
          // biome-ignore lint/suspicious/noArrayIndexKey: the pieces are a fixed cut of one text
          <mark key={index} className={styles.mark}>
            {piece.text}
          </mark>
        ) : (
          // biome-ignore lint/suspicious/noArrayIndexKey: the pieces are a fixed cut of one text
          <Fragment key={index}>{piece.text}</Fragment>
        ),
      )}
    </>
  );
}
