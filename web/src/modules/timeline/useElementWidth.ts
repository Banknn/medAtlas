import { useLayoutEffect, useState } from "react";

/**
 * The width of an element in pixels, kept up to date as the window changes. The chart is drawn in
 * pixels so that its marks can be kept a readable size, and it needs to know how much room it has.
 * Give the returned function to the element's `ref`; it also works when the element appears later.
 * Before the element is measured (and where nothing can be measured, as in a test), the width is the
 * fallback.
 */
export function useElementWidth<T extends HTMLElement>(fallback = 640) {
  const [element, setElement] = useState<T | null>(null);
  const [width, setWidth] = useState(fallback);
  useLayoutEffect(() => {
    if (!element) return;
    const measure = () => {
      const measured = element.getBoundingClientRect().width;
      if (measured > 0) setWidth(Math.round(measured));
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [element]);
  return [setElement, width] as const;
}
