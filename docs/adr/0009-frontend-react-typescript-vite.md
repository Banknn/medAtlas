# ADR-0009: Frontend with React, TypeScript, Vite, and a small custom component layer

**Status:** Accepted (2026-10-03, confirmed by the project owner)

## Context
The frontend must be TypeScript, follow `core/ components/ modules/ pages/`, feel like a high-quality
global product (typography, accessibility, i18n-readiness, loading/empty/error states), and stay
independent of the backend module structure. It will later need rich data views (timelines, evidence,
review workflows).

## Decision
- **React 19 + TypeScript 5.9 (strict)**, built with **Vite**. Layout lives in `web/src/` as
  `core/` (API client, i18n, formatting, query client, theme, providers), `components/` (reusable UI),
  `modules/` (one folder per product capability; M1 has `status`), `pages/` (route table and pages).
  Dependencies point one way: pages, then modules, then components, then core.
- **Routing:** React Router. **Server state:** TanStack Query (in `core/query` and each module's data
  layer). **API client:** `openapi-fetch` with types generated from the contract (ADR-0010).
- **UI:** a small set of our own components styled with **CSS Modules** and design tokens (CSS custom
  properties in `core/theme/tokens.css`), light and dark by `prefers-color-scheme`, self-hosted Inter via
  `@fontsource-variable/inter`. No component library or utility-CSS framework yet.
- **i18n:** `i18next` + `react-i18next` with compile-time-checked keys; dates and numbers go only through
  `core/format` using the browser locale and `Intl`.
- **Quality tooling:** **Biome** (lint, format, import order, accessibility lint), **Vitest** with
  **Testing Library** and **jsdom**, **MSW** for network-level API mocking, **axe-core** for accessibility
  checks in tests.
- Package manager: **pnpm** (version pinned by `packageManager`).

## Alternatives considered
- **Next.js / Remix:** server rendering and routing conventions we do not need for an authenticated
  research app, with more framework behavior.
- **Vue / Svelte:** capable; React has the broadest ecosystem for data-heavy UI and accessible primitives
  we will want later.
- **Tailwind or a component library (MUI, Chakra, shadcn):** faster to start, but they impose a visual
  language; the project wants a deliberate, domain-specific design and few dependencies at M1. Accessible
  headless primitives (for example Radix) can be added per component when dialogs and menus arrive.
- **ESLint + Prettier:** the conventional pair; Biome is one tool with one config and covers the same ground.
- **vitest-axe:** an unmaintained fork whose types target Vitest's old global namespace; using axe-core
  directly is simpler and stays current.

## Why
React plus TypeScript is a safe, well-documented base; Vite keeps the dev loop fast; owning a small
component layer lets the design and the provenance/uncertainty components (AGENTS.md section 6) be
first-class from the start.

## Consequences
- **TypeScript is pinned to 5.x.** TypeScript 7's native compiler no longer exposes the JavaScript API
  that `openapi-typescript` requires. Revisit when that tool supports TypeScript 7.
- We maintain our own components and tokens, including their accessibility.
- jsdom does not compute layout or colour contrast; those were checked in a real browser in M1 and need a
  browser-based test once the UI grows (deferred, see the M1 report).
- Biome's CSS rules are newer and less configurable than Stylelint; one rule is disabled for the
  reduced-motion reset.
- Versions are very recent (Vite 8, Vitest 5, React Router 8, MSW 3); expect occasional API churn.

## What would justify revisiting
Needing server rendering or SEO, a design system requirement from stakeholders, the component layer
becoming a maintenance burden, or `openapi-typescript` supporting TypeScript 7.

## Amendments

### 2026-10-03: typeface changed from Inter to the IBM Plex family
*Status: **Accepted** (2026-10-13, confirmed by the project owner; proposed 2026-10-03). The owner asked for a more
modern, worldwide interface; the typeface is the part of that request that touches this ADR. The rest of the
visual refresh (layout, colour, components) is not an architecture decision and is described in ARCHITECTURE
section 5. The fonts had already shipped with M2; accepting the amendment changed no code.*

- **Decision.** The self-hosted typeface changes from Inter (`@fontsource-variable/inter`) to **IBM Plex Sans**
  (`@fontsource-variable/ibm-plex-sans`) for Latin, **IBM Plex Sans Thai** (`@fontsource/ibm-plex-sans-thai`,
  weights 400, 500, 600) for Thai, and **IBM Plex Mono** (`@fontsource/ibm-plex-mono`, 400) for hashes and
  identifiers. Everything else in this ADR stands (React, Vite, CSS Modules with tokens, i18next, Biome, and so on).
- **Why.** Inter has no Thai glyphs, so Thai text fell back to whatever the operating system had. Plex Sans and
  Plex Sans Thai are drawn to match, so Latin and Thai sit together as one voice, and the family covers further
  scripts (Cyrillic and Greek in the package we use; Arabic, Hebrew, Devanagari, and CJK in sibling packages), which
  suits an interface meant for any language.
- **Cost.** Three font packages instead of one. Each file is split by script and fetched only when a page shows
  that script: about 58 kB of fonts for an English page and about 81 kB for a Thai page. Production builds still
  contain every subset (and a legacy format that browsers do not request), which makes `dist/` larger than the
  download.
- **What would justify reverting.** A Thai-capable face the project prefers, a need to drop the Mono face, or the
  font weight budget becoming a problem.

