/// <reference types="node" />
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

/**
 * Colour contrast of the design tokens, in the light and the dark theme.
 *
 * `expectNoAxeViolations` cannot check contrast (jsdom computes no styles), so until this test it was
 * reviewed by hand and in a real browser. This reads the real `tokens.css` and every CSS module, so a
 * colour changed in either breaks a test instead of a reader. It checks the rule ARCHITECTURE 5.1 sets:
 * every text pair at least 4.5:1, and the edge of a control at least 3:1. It does not replace looking
 * at the page in a real browser (it knows nothing about layout, focus, or which element is on which
 * background); it covers the part that is arithmetic.
 */

type Tokens = Record<string, string>;

const SRC = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const tokensCss = readFileSync(join(SRC, "core", "theme", "tokens.css"), "utf8");

/** Every CSS module under src, by path relative to src. */
const modules: Record<string, string> = {};
for (const file of readdirSync(SRC, { recursive: true, encoding: "utf8" })) {
  if (file.endsWith(".module.css")) {
    modules[relative(SRC, join(SRC, file))] = readFileSync(join(SRC, file), "utf8");
  }
}

function parseTokens(css: string): Tokens {
  const tokens: Tokens = {};
  for (const match of css.matchAll(/(--color-[\w-]+):\s*(#[0-9a-fA-F]{6})\b/g)) {
    tokens[match[1] as string] = (match[2] as string).toLowerCase();
  }
  return tokens;
}

// The dark theme is the same tokens with some overridden, in the prefers-color-scheme block.
const darkStart = tokensCss.indexOf("@media (prefers-color-scheme: dark)");
const light = parseTokens(tokensCss.slice(0, darkStart));
const dark: Tokens = { ...light, ...parseTokens(tokensCss.slice(darkStart)) };
const THEMES: [string, Tokens][] = [
  ["light", light],
  ["dark", dark],
];

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((at) => {
    const channel = Number.parseInt(hex.slice(at, at + 2), 16) / 255;
    return channel <= 0.03928 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** WCAG 2.x contrast ratio between two #rrggbb colours (1 to 21). */
function ratio(a: string, b: string): number {
  const [lighter, darker] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (lighter + 0.05) / (darker + 0.05);
}

interface Pair {
  text: string;
  background: string;
  where: string;
}

/** Every rule of every CSS module that sets both a text colour and a background colour from tokens. */
function declaredPairs(): Pair[] {
  const pairs: Pair[] = [];
  for (const [file, css] of Object.entries(modules)) {
    for (const rule of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
      const selector = (rule[1] as string).trim().split("\n").pop()?.trim() ?? "";
      const body = rule[2] as string;
      const text = body.match(/(?<![-\w])color:\s*var\((--[\w-]+)\)/)?.[1];
      const background = body.match(/(?<![-\w])background(?:-color)?:\s*var\((--[\w-]+)\)/)?.[1];
      if (text && background) {
        pairs.push({ text, background, where: `${file} ${selector}` });
      }
    }
  }
  return pairs;
}

describe("the contrast arithmetic", () => {
  it("gives the known ratios", () => {
    expect(ratio("#000000", "#ffffff")).toBeCloseTo(21, 5);
    expect(ratio("#ffffff", "#ffffff")).toBeCloseTo(1, 5);
    expect(ratio("#767676", "#ffffff")).toBeGreaterThanOrEqual(4.5); // the lightest grey that passes
    expect(ratio("#777777", "#ffffff")).toBeLessThan(4.5);
    expect(ratio("#777777", "#ffffff")).toBeCloseTo(ratio("#ffffff", "#777777"), 10);
  });

  it("reads both themes from the real token file", () => {
    expect(darkStart).toBeGreaterThan(0);
    expect(light["--color-surface"]).toBe("#ffffff");
    expect(dark["--color-surface"]).not.toBe(light["--color-surface"]);
    expect(Object.keys(dark).sort()).toEqual(Object.keys(light).sort());
  });
});

describe.each(THEMES)("text colours in the %s theme", (_name, tokens) => {
  const pairs = declaredPairs();

  it("finds the pairs the app declares, including the three verification states", () => {
    expect(pairs.length).toBeGreaterThanOrEqual(8);
    const badge = (selector: string) =>
      pairs.find(
        (p) => p.where.includes("ProvenanceBadges.module.css") && p.where.endsWith(selector),
      );
    expect(badge(".verified")).toMatchObject({
      text: "--color-positive",
      background: "--color-positive-bg",
    });
    expect(badge(".corrected")).toMatchObject({
      text: "--color-info",
      background: "--color-info-bg",
    });
    expect(badge(".rejected")).toMatchObject({
      text: "--color-critical",
      background: "--color-critical-bg",
    });
  });

  it("every declared text-on-background pair is at least 4.5:1", () => {
    const failures: string[] = [];
    for (const pair of pairs) {
      const text = tokens[pair.text];
      const background = tokens[pair.background];
      if (!text || !background) {
        failures.push(`${pair.where}: unknown token ${pair.text} or ${pair.background}`);
      } else if (ratio(text, background) < 4.5) {
        failures.push(
          `${pair.where}: ${pair.text} on ${pair.background} is ${ratio(text, background).toFixed(2)}:1`,
        );
      }
    }
    expect(failures).toEqual([]);
  });

  it.each([
    ["--color-text", "--color-bg"],
    ["--color-text", "--color-surface"],
    ["--color-text", "--color-sunken"],
    ["--color-text-muted", "--color-bg"],
    ["--color-text-muted", "--color-surface"],
    ["--color-text-muted", "--color-sunken"],
    ["--color-accent", "--color-bg"],
    ["--color-accent", "--color-surface"],
    ["--color-positive", "--color-surface"],
    ["--color-critical", "--color-surface"],
    ["--color-info", "--color-surface"],
    // The data-health summary sets its words on the tint of its state (M9), in the page's own ink and
    // in the muted ink of the line beneath its title.
    ["--color-text", "--color-positive-bg"],
    ["--color-text", "--color-critical-bg"],
    ["--color-text", "--color-info-bg"],
    ["--color-text-muted", "--color-positive-bg"],
    ["--color-text-muted", "--color-critical-bg"],
    ["--color-text-muted", "--color-info-bg"],
  ])("%s on %s is at least 4.5:1", (text, background) => {
    expect(ratio(tokens[text] as string, tokens[background] as string)).toBeGreaterThanOrEqual(4.5);
  });

  it.each(["--color-surface", "--color-bg"])(
    "the edge of a control is at least 3:1 against %s",
    (background) => {
      expect(
        ratio(tokens["--color-border-strong"] as string, tokens[background] as string),
      ).toBeGreaterThanOrEqual(3);
    },
  );
});
