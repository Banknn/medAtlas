---
name: medatlas-milestone
description: Implement exactly one MedAtlas roadmap milestone end to end (read the repository's sources of truth, plan, implement only that milestone, verify, document, report) and then stop. Run it explicitly as `/medatlas-milestone M2`, optionally followed by milestone-specific instructions. With no argument it asks which milestone or task to run and does not guess.
argument-hint: "[milestone id, e.g. M2] [optional milestone-specific instructions]"
disable-model-invocation: true
---

# MedAtlas milestone workflow

Invocation input (may be empty): `$ARGUMENTS`

You are working on MedAtlas: a research and engineering platform for medical-document data. It is **not**
a clinical system. The repository documentation is the source of truth. Do not rely on memory of earlier
sessions or on this skill for facts about the project's current state, roadmap status, or technology: read
them from the repository every time.

## 0. Interpret the invocation

- The first word of the input is the milestone identifier. Roadmap IDs are stable and may have suffixes
  (`M2`, `M5a`). Everything after it, plus any milestone-specific instructions given earlier in this
  conversation, are requirements from the user. The roadmap entry is the baseline; user instructions refine it.
- **Blank input:** do read-only reconnaissance only (roadmap milestone map and status, milestone reports,
  `git status`, branch, recent log). Then ask which milestone or task to run, with options taken from what
  the documents say (not from assumption). Do not pick one, do not assume the "next" milestone, do not edit
  anything. Stop after asking.
- An identifier that is not in the roadmap: ask.

## 1. Read before acting

Read the files themselves; do not skim from memory. Do all of this before planning:

1. `AGENTS.md`: the binding engineering rules.
2. `docs/ROADMAP.md`: how-to-use rules, the anti-early-implementation rules and earliest-milestone table,
   the milestone map, the **full entry** for the target milestone (objective, scope, database, backend,
   frontend, AI, tests, deliverables, **out of scope**, depends-on, any "human decision required first"),
   the entries of its dependencies, the change log, and the next-milestone section.
3. `README.md` plus the build files it points to (Makefile, CI workflow, env example): how to set up, run,
   and check the project. Use the project's own commands.
4. `docs/PROJECT.md` (medical safety boundaries, non-goals) and `docs/ARCHITECTURE.md` (modules, dependency
   rules, API, testing, observability, security baseline).
5. `docs/DATA-MODEL.md`: modeling principles, table ownership, cross-cutting rules, and every entity and
   lifecycle the milestone touches. `docs/AI-ARCHITECTURE.md` whenever the milestone touches AI, prompts,
   extraction, retrieval, or evaluation.
6. `docs/adr/README.md` (note every status) and each ADR the milestone touches or could contradict. When in
   doubt, read it.
7. `docs/milestones/*.md`: at least the dependencies' reports and the most recent one (limitations,
   technical debt, deferred work, pre-existing failures, next-milestone notes).
8. `docs/PLAYBOOK.md`, the user guide to the application as it works today: know which user-facing workflows
   it documents, so you can tell what your milestone changes for users.
9. Git: `git status`, branch, `git log --oneline -10`, `git diff --stat`. Record the starting state.
10. The existing code in the affected areas and one existing reference module or page, so new code matches
    naming, layering, comment density, and test style.

## 2. Preflight gates: ask first, with a recommendation

Use AskUserQuestion before proceeding if any of these hold:

- The milestone is already marked complete (ask whether to fix, extend, or redo it).
- A dependency is not complete according to the roadmap and its milestone report.
- The roadmap entry requires a human decision that is not recorded, or an ADR the work relies on is only
  `Proposed`.
- Documents contradict each other or the user's instructions in a way that changes scope, domain model,
  security, or architecture, or an essential requirement is missing.
- The user's instructions add or remove scope relative to the roadmap. That is a roadmap amendment: confirm
  it, then record it in the roadmap change log. Never build it silently.
- Uncommitted changes already exist in files you would need to modify.

Precedence: `AGENTS.md` rules and accepted ADRs outrank a milestone prompt. If a milestone prompt conflicts
with them, surface the conflict; do not choose silently. Do **not** ask about trivial details: decide,
and note the decision in the report.

## 3. Plan

Write a concise plan, show it, and proceed unless a gate fired:

- Scope in and out (copy the roadmap's "out of scope" verbatim).
- **Acceptance criteria**: a checkable list derived from the roadmap entry and user instructions, each with
  how it will be verified.
- Affected modules, database, API, AI, frontend, and the tests each needs.
- Docs to update; any ADR required for a material architecture decision; risks and assumptions.
- **Playbook impact:** whether the milestone is expected to add, change, or remove anything users see (the
  gate in section 6), so the Playbook work is planned rather than discovered at the end.

## 4. Implement

Work incrementally and keep the diff scoped.

**Scope**
- Implement only this milestone. Roadmap scope is a ceiling, not a floor: do less if simpler suffices,
  never more.
- The earliest-milestone table is binding. Nothing from a later milestone: no table, column, enum value,
  endpoint, module, route, navigation item, dependency, stub, or placeholder; no speculative schema; no
  dormant abstraction. Do not build anything listed under this milestone's "out of scope".
- If a later capability is genuinely needed, do not build it silently: explain why, propose a roadmap
  amendment, and wait. If it blocks you, build the smallest version, mark it "pulled forward", and record
  the debt.
- Deferred ideas go in the report's "Deferred work", never into code.
- Leave out-of-scope problems alone (document them if relevant). Fix failures this milestone causes. Do
  not silently rewrite unrelated pre-existing failures; document those that affect verification.
- Do not refactor or restyle unrelated code. Do not delete or overwrite the user's changes.

**Code and decisions**
- Follow the accepted ADRs for stack and conventions; do not re-litigate them or add another framework or
  provider. Match the surrounding code: simple, explicit, inspectable, no hidden framework behavior.
- Respect the layer layout and dependency rules in `AGENTS.md` and `docs/ARCHITECTURE.md` (controllers thin,
  business logic in services, SQL in repos, transactions opened by services, cross-module access through
  services, one owning module per table). Do not create empty layers.
- Frontend: follow the documented structure, keep pages thin, give every screen loading, empty, error, and
  partial states, keep it accessible, keyboard-usable, responsive, and i18n-ready (no hardcoded language,
  locale, date, number, or currency assumptions), and keep the research-use notice visible.
- API: keep the contract explicit; regenerate committed derived artifacts with the project's documented
  command and verify there is no drift. Errors carry stable codes and never carry medical content.
- Make routine engineering decisions yourself. A decision that significantly changes product direction,
  domain model, architecture, security model, or long-term technology strategy needs an ADR written as
  `Proposed` (only the project owner accepts) and surfaced. Never silently alter an accepted ADR or domain
  semantics; propose a superseding ADR or dated amendment and get approval first.

**Database**
- Schema changes only through new, versioned, forward-only migrations that apply cleanly from empty.
- **Never edit, rename, reorder, or delete a migration that exists in the repository; assume it has been
  applied somewhere.** Fix mistakes with a new migration.
- Be explicit about tables, keys, constraints, indexes, and nullability. Enforce domain rules in the database
  (foreign keys, checks, uniqueness), and test that bad data is rejected. JSONB only for what the data model
  allows. Create only what this milestone's code uses. Update `DATA-MODEL.md` if the implementation refines it.

**Medical safety, provenance, AI** (`AGENTS.md` sections on medical data safety and AI; `PROJECT.md` safety boundaries)
- Never build or enable diagnosis, treatment recommendation, prescribing, dosing, triage, or autonomous
  clinical decisions. Saying what a document states is allowed; advising what to do about it is not.
- Keep these categories distinct in data, API, and UI: source, AI-extracted, normalized, human-verified,
  AI-generated interpretation, inferred, uncertain, missing. Never present AI output, interpretation, or
  inference as verified fact. No code path may mark a fact verified without a recorded human decision.
- Preserve provenance (document, location, method, model, prompt version, time, verification history) and
  uncertainty. Never discard source information because a normalized form exists. Sources are immutable;
  supersede, never overwrite.
- Never invent medical facts, evidence, citations, source locations, or terminology codes. Absent information
  is recorded as missing or unknown, never filled in.
- Never infer, suggest, or silently change which subject a document belongs to; assignment is an explicit,
  recorded user action per the accepted ADR.
- AI output is untrusted: parse, schema-validate, domain-validate, attach provenance, assign a state,
  optionally human-review, then persist. Deterministic code, not the model, locates evidence. Keep providers
  replaceable behind an interface. Evaluate AI features systematically (golden, regression, adversarial,
  structured-output cases). Normal CI never needs a live LLM: use deterministic mocks, fixtures, or recordings.
- **Synthetic data only** in tests, fixtures, seeds, demos, docs, screenshots, and logs. Never real patient data.
- Never log sensitive medical content; log identifiers, sizes, durations. Pipelines record stage, model,
  prompt version, validation result, duration, errors, and verification state. Never commit secrets.

**Git and the working tree**
- Never commit, push, amend, rebase, reset, stash, force anything, rewrite history, or switch or create
  branches unless the user explicitly asks. Do not stage files; inspect with `git diff` and `git add -n`.
- Never discard or revert changes you did not make (`checkout`/`restore`/`clean`). Leave pre-existing
  uncommitted changes untouched and list them in the report. If a file you must edit already has such
  changes, edit surgically and say so.

## 5. Verify

- Run the project's real checks from `README.md`, the build files, and CI: formatting, lint, types, all
  relevant tests, and the build, then the broader suite when practical. Start the project's documented local
  services (for example the database) if the tests need them, and say you did.
- Database: migrations apply from empty, a re-run applies nothing, constraints are exercised by tests.
  API: contract regenerated, drift check passes, error paths tested. Frontend: loading, empty, and error states
  and accessibility checks. AI: validation, adversarial, and evaluation tests on deterministic fixtures.
- Choose tests from the project's levels (unit, integration, API, database, contract, end to end, golden,
  AI evaluation, adversarial). Test behavior, not implementation, and not just for coverage. Never weaken,
  skip, or delete a test to get green.
- Review the whole diff, including untracked files. Audit scope against the earliest-milestone table and the
  milestone's "out of scope": no later-milestone table, endpoint, module, route, or dependency. Also confirm:
  no real patient data, no secrets, no leftover debugging, no unrelated changes, generated artifacts in sync,
  docs match the code.
- If the Playbook changed (section 6), check each workflow you wrote or changed against the running
  application, and check that the interface text it quotes matches the locale files. If you could not run
  the application, say so in the report instead of implying the steps were tried.
- **Never claim a check passed unless you ran it in this session and saw it pass.** Record the exact
  command and result. State plainly which checks failed, were skipped, or could not be run, and why,
  including failures that existed before your work. Compiling is not completion.

## 6. Document

- Write `docs/milestones/<ID>.md`, modeled on the most recent report and covering the sections required by
  `AGENTS.md`: objective, scope (including what was deliberately not done), implementation, architecture
  impact, database changes, API changes, AI changes, tests, verification (commands, actual results, date),
  limitations, technical debt, deferred work, next milestone. Also include acceptance-criteria status (met,
  partly met, not met, each with evidence), important decisions, and unrun or failed checks. Include the
  Playbook outcome line required by the gate below.
- Update `docs/ROADMAP.md` (the milestone's status, a dated change-log entry, the next-milestone pointer
  as information only), `README.md` if setup or commands changed, `ARCHITECTURE.md`, `DATA-MODEL.md`, and
  `AI-ARCHITECTURE.md` if the design changed (flag it in the report), and the ADR index. Correct any existing
  statement your work made false.
- Write any new ADR as `Proposed`. Use the real current date, never an invented one.

### Playbook gate (mandatory; resolve it before declaring the milestone complete)

`docs/PLAYBOOK.md` is the user guide to the application as it works today. Decide from the actual diff and
the running application, not from the plan, whether this milestone:

- adds a new user-facing workflow,
- changes an existing user-facing workflow,
- changes validation or restrictions visible to users,
- changes navigation or page structure,
- changes terminology users see, or
- removes or deprecates an existing user-facing capability.

**If any of these applies:**

1. Update `docs/PLAYBOOK.md` in this same milestone.
2. Add sections for new workflows where needed, following the structure of the existing workflow sections.
3. Update existing instructions whose behavior changed, including any table of terms or messages whose
   wording changed.
4. Remove, or clearly mark as obsolete, the instructions for a workflow that was removed or deprecated.
5. Do not document implementation details that are irrelevant to users.
6. Do not document future or planned functionality: describe only what exists when the milestone is complete.

Keep the headings stable and edit the affected sections rather than rewriting the guide. Keep its safety
boundary and synthetic-data statements intact. Quote interface text exactly as the interface shows it (it
must match the locale files). Set its "Last updated for milestone" line to this milestone.

**If none applies:** do not change the Playbook merely to satisfy this rule. Read it, confirm it is still
accurate, and say so.

Either way, record the outcome. The milestone report and your final reply must each state exactly one of:

- `Playbook updated`, followed by the affected sections.
- `Playbook reviewed; no user-facing changes`.

A milestone report without one of these lines is incomplete.

## 7. Report, then stop

Reply with: what was implemented; files changed (grouped); database and API changes; tests and checks with
the commands run and their actual results; acceptance-criteria status; the Playbook outcome line (see the
gate in section 6); limitations, unrun or failed checks, and decisions awaiting the project owner (for
example `Proposed` ADRs); and `git status`, noting any changes that were there before you started.

Then **stop**. Do not commit or push. Do not start the next milestone, even if the roadmap names it.
