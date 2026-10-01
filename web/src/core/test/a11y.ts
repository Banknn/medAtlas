import axe from "axe-core";
import { expect } from "vitest";

/**
 * Fail the test if axe finds accessibility violations in the rendered DOM.
 *
 * Colour contrast is not checked here because jsdom does not compute layout or styles; contrast of
 * the design tokens is reviewed by hand and should be re-checked in a real browser.
 */
export async function expectNoAxeViolations(container: Element): Promise<void> {
  const results = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
  expect(
    results.violations.map((v) => `${v.id}: ${v.help} (${v.nodes.length} element(s))`),
  ).toEqual([]);
}
