# ADR-0019: Browser end-to-end tests

**Status:** Proposed (written 2026-10-16 in the M6 remediation pass; only the project owner accepts it), and **deferred by the
project owner on 2026-10-20**: see *Owner's decision (2026-10-20): deferred*. The repository's ADR statuses are `Proposed`,
`Accepted`, and `Superseded`, with no `Deferred`, so it stays `Proposed`; it is neither accepted nor rejected. **Nothing in it has
been installed, configured, or run, and nothing in it is a requirement of M6 or of any other milestone.** It exists because the M6 closure review found that the real-browser walkthrough behind M6's
"49 of 49 checks" lives only in a throwaway scratch directory and cannot be re-run from the repository, and because making it
reproducible is a dependency, environment, and CI decision (ARCHITECTURE section 9 lists end-to-end tests, "a few critical
journeys", but the repository has never had the tooling to run one).

## Owner's decision (2026-10-20): deferred
The project owner chose to **defer** the Playwright browser end-to-end tests. Browser automation is **not** adopted now and is
**not** a new requirement for M6. Concretely:
- No `@playwright/test` dependency, `playwright.config.ts`, `web/e2e/`, `scripts/e2e.sh`, `make e2e`, or `e2e` CI job is added.
  This ADR changed no file other than itself.
- M6 is not blocked by it. M6's real-browser evidence stays a manual, recorded check that is **not reproducible from the
  repository** (as the M6 report says); the parts that are logic or arithmetic stay covered by the normal gate (the review journey
  at the API, the web tests, and the contrast test; see *Context*).
- The proposal below is kept unchanged as the proposal, so that a later decision starts from it. Accepting, rejecting, or
  superseding it is a future decision of the owner; nothing here pre-empts it. The triggers for taking it up again are those under
  *What would justify revisiting*.

## Context
- **What the repository can run today.** Backend: `pytest` with a real PostgreSQL, the real worker, and an in-process API
  (`TestClient`). Web: `vitest` with jsdom, Testing Library, `msw` (a mocked network), and `axe-core` (without colour contrast,
  because jsdom computes no styles). There is **no** browser, no Playwright or Cypress, and no CI job that runs the API, the worker,
  and the web app together. `a11y.ts` says contrast is "reviewed by hand and should be re-checked in a real browser".
- **What the M6 remediation made reproducible without a browser** (all in the normal gate, no new dependency):
  `backend/tests/api/test_review_journey.py` (upload, subject, parse, extract through the worker, review, correct, reject, reopen,
  a stale decision, export), the web tests of the review workspace (keyboard, Thai, accessibility without contrast, every state),
  and `web/src/core/theme/contrast.test.ts` (the contrast arithmetic of every colour pair in both themes).
- **What still needs a real browser, and is therefore not reproducible from the repository today:** that the model's reading and
  the document sit side by side at a 1280 px window (M6's first walkthrough found they were **stacked**, a defect no jsdom test
  could see), that nothing scrolls sideways at 375 px, that focus lands where the code intends and the shortcuts work through a
  real keyboard, that Thai and dark mode render without clipping, and axe with colour contrast on the rendered page.
- **What the walkthrough was.** A Python script (Playwright, Chromium) against a scratch database, the real API, the real worker
  (offline replay provider), and the Vite dev server. It is not in the repository, it depends on a package the project does not
  declare (Playwright is installed in one developer's user directory), and its result must not be cited as reproducible.

## Proposal (not a decision)
Add a small, opt-in browser suite for the critical journeys only, starting with M6's.

**Tool: Playwright Test (Node), in `web/`.** `@playwright/test` as a development dependency, one `playwright.config.ts`, tests in
`web/e2e/`, no page-object framework. `axe-core` is already a dependency and is injected into the page (no
`@axe-core/playwright`). The first suite is about eight tests, each a part of the walkthrough:

1. the queue's order and reasons, and the fact beside its document (a side-by-side check by bounding boxes at 1280 px);
2. verify and undo; reject refused without a reason, then recorded; reopen from the rejected list; the facts page hiding and
   showing a rejected fact, and **Review this fact** opening that fact;
3. correcting an observation: the form says the time stays, an unchanged correction is refused, the saved fact is revision 2 with
   the time and the evidence unchanged and the original kept;
4. the keyboard: J, K, V, R, C, O, Escape, Ctrl+V, typing in the reason box;
5. a decision made by someone else meanwhile (through the API), the stale one refused, nothing overwritten;
6. a 375 px window: no sideways scroll, with and without the correction form;
7. Thai (no raw translation key) and dark mode (`colorScheme: "dark"`);
8. axe **with colour contrast** on the workspace and the forms, in light, dark, and Thai, and no console error or warning other
   than a deliberate `409`.

**Orchestration: one script, `scripts/e2e.sh`, in the style of `scripts/db.sh`.** It creates a scratch database next to the
development one, runs `medatlas migrate` and `medatlas seed` on it, starts the API, the worker, and `vite preview` (or `dev`) on
spare ports, waits for `/api/v1/health`, runs `pnpm exec playwright test`, and tears everything down, dropping the scratch
database. The development database is never touched. `make e2e` wraps it. It is **not** part of `make check` at first.

**CI: one new job, `e2e`,** with the same PostgreSQL service as the backend job, `uv sync --frozen`, `pnpm install
--frozen-lockfile`, a cache of the browser keyed by the Playwright version, `pnpm exec playwright install --with-deps chromium`,
and `scripts/e2e.sh`. It runs on pushes, as the others do, and can be made non-blocking until it has proved stable.

## Options
| | Playwright Test in `web/` (proposed) | Python Playwright as a backend dev dependency | No browser tests |
|---|---|---|---|
| fits the stack | yes: TypeScript, `pnpm`, next to the code it tests | a second language in the web's tests | n/a |
| reuses what exists | the web's `axe-core`; the project's scripts | the backend's database fixtures could create the scratch database | everything |
| new dependency | `@playwright/test` (+ a browser: **about 190 MB** for the headless shell alone and **about 530 MB** for the default install, as measured in one developer's cache; cached in CI) | `playwright` (+ the same browser), and a lockfile change in `uv.lock` | none |
| CI cost | one job, with three processes to keep alive; **the time has not been measured** | the same | none |
| catches the stacked panes, a 375 px overflow, a focus bug | yes | yes | no: found only by a person looking |
| main risk | browser and timing flake; a started-by-script stack to debug | the same, in an unusual place | regressions in layout and contrast reach a reviewer first |

## Consequences if accepted
- A lockfile change (`web/pnpm-lock.yaml`) and a new CI job; a browser (about 190 to 530 MB) is downloaded on each developer machine that runs it.
- The walkthrough's checks become tests that anyone can run and that fail when the layout, a colour, or a shortcut regresses.
- Tests and traces would hold only synthetic documents and synthetic reviewer text (AGENTS section 7); traces and screenshots
  are build artifacts, not committed.
- A flaky test is a cost: the suite stays small, has no retries by default, and waits on states, not on time (the M6 walkthrough's
  first runs failed on three mistakes of this kind in the script, none in the application).

## Consequences if rejected
- M6's browser evidence stays a manual, recorded check, described in the M6 report as **not reproducible from the repository**.
  Each milestone that changes layout or colour repeats it by hand. The parts that are arithmetic (contrast) and the parts that are
  logic (the journey, the keyboard, Thai strings) stay covered by the normal gate.

## Alternatives considered
- **Cypress, Selenium.** Larger or older tooling than the project needs, with no advantage here.
- **Visual-regression screenshots.** Fragile across machines and fonts; the properties that matter (side by side, no overflow,
  contrast) can be asserted directly.
- **Component tests in a real browser (vitest browser mode).** Would give real layout without the stack, but it is a different
  runner from the one the web already uses, and the journey crosses the API, the worker, and the database, which a component test
  does not.
- **Keeping the walkthrough script in the repository, unwired.** It would run only where someone had installed a package the
  project does not declare, which is the problem, not the fix.

## What would justify revisiting
A second milestone that changes layout or colour (M8's timeline is the likely one), a layout regression found by a person after
merge, or a CI platform that makes browsers cheap.
