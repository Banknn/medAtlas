/**
 * Offsets in the API count Unicode code points (the unit the backend stores them in), while a
 * JavaScript string counts UTF-16 code units. They agree for most text, including Thai, and differ
 * for characters outside the Basic Multilingual Plane such as many emoji. Cutting a string by the
 * API's offsets must therefore count code points, or a highlight lands in the wrong place.
 */
export interface Highlighted {
  before: string;
  match: string;
  after: string;
}

/**
 * Split `text` around the range [start, end) counted in code points. A range that does not fit the
 * text (a stale offset) is clamped, so the screen shows the text unhighlighted rather than failing.
 */
export function splitAtCodePoints(text: string, start: number, end: number): Highlighted {
  const points = Array.from(text);
  const from = Math.min(Math.max(0, start), points.length);
  const to = Math.min(Math.max(from, end), points.length);
  return {
    before: points.slice(0, from).join(""),
    match: points.slice(from, to).join(""),
    after: points.slice(to).join(""),
  };
}
