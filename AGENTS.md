# AGENTS.md

Persistent engineering rules for MedAtlas. Every AI agent and every milestone must follow this file.
If a rule here conflicts with a milestone prompt, surface the conflict instead of silently choosing.

---

## 1. Project

**MedAtlas** is an AI + medical-data research and intelligence platform. It is a large, milestone-driven
engineering project for experimenting with modern AI and medical-data technologies.

Possible long-term capabilities (**none may be built before their milestone**):

- Medical document ingestion and parsing
- AI-assisted information extraction
- Structured medical data and terminology normalization
- Provenance and evidence tracking
- Human verification workflows
- Longitudinal medical timelines and temporal reasoning
- Hybrid and semantic/vector search
- Medical knowledge graphs
- Evidence-grounded AI research and agentic workflows
- Synthetic medical data
- AI evaluation and red-team testing
- FHIR/interoperability experiments

### What MedAtlas is NOT

MedAtlas is a research and engineering platform. It is **not** a clinical diagnosis system, treatment
recommendation system, prescribing system, or autonomous medical decision-making system.

---

## 2. Development Philosophy

Act like a senior engineer in a long-lived codebase.

- Prefer simple, correct, inspectable implementations over premature abstraction.
- Prefer explicit code and straightforward control flow. Avoid framework magic that hides behavior.
- Do not add abstractions, frameworks, or features for hypothetical requirements.
- Do not refactor or restyle unrelated code.
- Choose technology by simplicity, inspectability, testability, replaceability, local-dev experience,
  operational complexity, and fit to the actual problem, not popularity.

### Autonomy

The agent is expected to do roughly 90-95% of the work: inspect, create, modify, implement, migrate,
test, run, fix, document, verify. Make reasonable engineering decisions without asking about trivial
details.

Decisions that significantly change product direction, domain model, architecture, security model, or
long-term technology strategy must be **documented (ADR) and surfaced to the human**, not silently made.

### Human readability

A future developer must be able to find business logic, see where data comes from, locate database
queries, trace an API request end to end, understand AI processing, and learn why decisions were made.

---

## 3. Milestone Workflow

Work is done one milestone at a time. Implement only the current milestone. Never start the next
milestone automatically; stop when the current one is complete.

**Start of each milestone**

1. Read this file and the relevant docs.
2. Inspect the existing implementation, architecture, and conventions.
3. Identify the exact scope, and the affected modules, database, API, AI, frontend, and test needs.
4. Write a concise plan.

**Implement incrementally**, then:

1. Run relevant tests; fix failures.
2. Run broader verification when practical.
3. Inspect the final diff.
4. Update documentation.
5. Write the milestone report.

### Scope control

- Out-of-scope issues: leave them alone unless they block the milestone; document if appropriate; defer.
- Fix failures caused by the current milestone. Do not silently rewrite unrelated pre-existing failures;
  document them if they affect verification.

### Definition of Done

Apply the items that are relevant to the milestone:

- Implementation complete; code formatted and linted
- Tests written and passing
- Migrations and database constraints verified
- API and frontend behavior verified (including loading, empty, and error states)
- AI output validated where applicable
- Security and safety considerations addressed
- Documentation updated; milestone report written

Compiling is not completion.

---

## 4. Backend Architecture

Backend code is organized by domain module. Each module generally has:

```text
<module>/
├── type/
├── repo/
├── service/
└── controller/
```

| Layer | Responsibility | Must not |
|---|---|---|
| `type/` | Domain models, request/response types, enums, value objects, filters, DTOs | Hold business logic (unless it clearly belongs to the type) |
| `repo/` | Persistence: SQL, DB access, load/save | Contain business workflows or domain decisions |
| `service/` | Business logic, workflows, transactions, coordinating repos/services, AI/data pipelines | Handle HTTP concerns |
| `controller/` | API boundary: request parsing, authn/authz, boundary validation, calling services, response mapping | Contain business logic (keep thin) |

- Cross-module service calls are allowed when the workflow genuinely crosses modules. Do not create
  artificial isolation for purity.
- Database queries must stay easy to inspect.
- Layers may be omitted in a module that does not need them; do not create empty layers.
- The concrete backend language, framework, and project layout are decided in the first milestone that
  needs them and recorded in an ADR. This file does not prescribe them.

---

## 5. Database

PostgreSQL is the primary relational database.

- Design is explicit and inspectable: tables, columns, primary/foreign keys, unique and check
  constraints, indexes, and nullability.
- Enforce important domain rules in the database where appropriate, not only in application code.
- Do not use JSON/JSONB in place of relational modeling for stable, queryable domain concepts. JSON/JSONB
  is acceptable for raw external data, provider-specific data, semi-structured documents, flexible
  metadata, and raw AI output before normalization.
- All schema changes go through versioned, reproducible migrations. Never change the schema silently.
- Migrations are verified (apply cleanly from empty) and constraints are tested.

---

## 6. Frontend

The frontend uses TypeScript, conceptually organized as:

```text
web/
├── core/         shared infrastructure and foundations
├── components/   reusable UI components
├── modules/      feature/domain-specific code (one per major capability)
└── pages/        application pages/entry points; compose modules and components
```

Pages stay thin and do not accumulate business logic.

### Product quality

The UI should feel like a high-quality global product, not an internal prototype. Prioritize:

- Clear information hierarchy, strong typography, responsive layouts
- Accessibility and keyboard usability
- Useful loading, empty, and error states, and clear feedback
- Professional data visualization
- Understandable presentation of medical evidence, provenance, confidence, and uncertainty

Be internationalization-ready: never hardcode assumptions about language, locale, date/time format,
timezone, number formatting, or currency.

Avoid card-heavy dashboards, decorative UI that does not aid usability, and generic CRUD screens where a
domain-specific workflow is clearer.

---

## 7. Medical Data Safety

Medical information is high-sensitivity data. The system must **not** diagnose, prescribe, recommend
treatment, make autonomous clinical decisions, or present generated interpretations as verified facts.

The data model and UI must keep these categories distinct:

- source information
- AI-extracted information
- normalized information
- human-verified information
- AI-generated interpretation
- inferred information
- uncertain information
- missing information

Preserve and expose uncertainty. Never fabricate medical evidence.

### Synthetic data only

Development, test, fixture, seed, demo, and example data must be synthetic. No real patient data in
source, fixtures, tests, screenshots, logs, docs, seeds, datasets, or any repository file. Synthetic data
should be realistic enough to exercise real medical-data workflows.

---

## 8. AI Rules

### AI output is untrusted

Treat all LLM output as untrusted input. Raw model output must never directly become trusted medical
data. It must be:

1. parsed
2. schema-validated
3. domain-validated
4. associated with provenance
5. assigned an appropriate state
6. optionally human-reviewed
7. persisted according to domain rules

The system must always be able to identify which data originated from AI. AI providers and models must
be replaceable; the core domain must not be coupled to one LLM provider or AI framework.

### Provenance

Wherever applicable, be able to answer: what document, page/section/location, extraction method, model,
and prompt/version produced the information; when; whether it was human-verified or corrected; and its
current state. Do not discard source information because a normalized form exists.

### Evidence

Distinguish direct evidence, extracted facts, normalized facts, derived information, model-generated
interpretation, inference, and uncertainty. Ground AI answers in available evidence once the milestone
supports it. Never invent citations, source locations, or supporting evidence.

### Evaluation

AI features are evaluated systematically, not by "looks good". Use as appropriate: golden datasets,
structured-output validation, extraction accuracy, retrieval evaluation, citation correctness,
hallucination tests, regression tests, adversarial cases, and confidence/uncertainty evaluation.

Normal CI must not depend on a live external LLM unless the milestone explicitly requires it. Use
deterministic mocks, fixtures, or recorded cases.

---

## 9. Testing

Every meaningful feature has appropriate automated tests, chosen from: unit, integration, API,
database, contract, end-to-end, golden, AI evaluation, and adversarial tests.

Test behavior rather than implementation details where practical. Do not write tests just to raise
coverage numbers.

---

## 10. Observability and Privacy

Important pipelines, especially AI and data processing, should record metadata such as processing
stage, model, prompt/version, validation result, duration, errors, and human verification state.

Do not log sensitive medical data. Observability must never become a channel for leaking medical
information.

---

## 11. Documentation and ADRs

Project knowledge lives in the repository. Documents are created when a milestone needs them, not in
advance. Expected eventual layout:

```text
AGENTS.md
docs/
├── PROJECT.md
├── ARCHITECTURE.md
├── DATA-MODEL.md
├── AI-ARCHITECTURE.md
├── ROADMAP.md
├── adr/
└── milestones/
```

- Update the relevant docs whenever architecture changes.
- Record significant decisions as ADRs in `docs/adr/` (database modeling, AI provider, vector DB,
  knowledge graph, document processing, interoperability, major boundaries, major technology choices).
- Each completed milestone has `docs/milestones/<MILESTONE>.md` covering: objective, scope,
  implementation, architecture impact, database changes, API changes, AI changes, tests, verification,
  limitations, technical debt, deferred work, and next milestone.
