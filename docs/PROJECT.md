# MedAtlas: Project Definition

This document defines **what MedAtlas is and why it exists**. It deliberately avoids implementation
architecture, technology choices, and schemas; those belong in `ARCHITECTURE.md`, `DATA-MODEL.md`,
`AI-ARCHITECTURE.md`, and ADRs. Engineering rules live in `/AGENTS.md`.

Status: initial vision. Sections marked *(assumption)* are working assumptions to be revisited.

---

## 1. Product Vision

MedAtlas is a research and intelligence platform that turns unstructured and semi-structured medical
documents into **structured, traceable, evidence-linked medical data**, and lets people explore that
data, such as longitudinal timelines, search, and questions, without ever losing sight of where each
piece of information came from or how much it can be trusted.

The central idea is **trustworthy medical data under AI assistance**: AI can read, extract, normalize,
and summarize at a scale humans cannot, but every AI-produced statement must remain visibly AI-produced,
traceable to a source, and open to human verification.

MedAtlas is also a deliberate engineering vehicle: a large, milestone-driven project for exploring modern
AI and medical-data technologies (extraction, terminology normalization, hybrid/semantic search,
knowledge graphs, temporal reasoning, agentic workflows, evaluation, interoperability) in a realistic
domain.

### Guiding principles

1. **Provenance over polish.** An answer without a traceable source is worse than no answer.
2. **Uncertainty is data.** Confidence, ambiguity, and missing information are preserved and shown, not smoothed over.
3. **AI proposes, humans decide.** AI output is untrusted until validated and, where relevant, reviewed.
4. **Source is never discarded.** Normalized data never replaces the original evidence.
5. **Research, not care.** MedAtlas supports understanding and experimentation, not clinical decisions.

---

## 2. Problem Statement

Medical information is fragmented, inconsistent, and hard to use:

- Most of it lives in **documents** (reports, discharge summaries, lab reports, clinical notes, letters),
  often scanned or loosely formatted, rather than in clean structured fields.
- The same concept is expressed many ways (abbreviations, local terms, different units, different
  languages), so it cannot be compared or searched reliably.
- A person's history is spread across many documents and time, so understanding **what happened, when,
  and in what order** requires manual reconstruction.
- Existing AI tools often produce fluent but ungrounded output. In medicine, an unsupported or
  fabricated statement is a safety problem, not a cosmetic one.
- Even correct extraction is hard to trust without seeing the original passage, who or what extracted it,
  and whether anyone verified it.

**The gap:** there is little tooling that combines AI-assisted extraction and exploration with rigorous
provenance, explicit uncertainty, human verification, and systematic evaluation. MedAtlas explores
how to build such a system and how to know whether it works.

---

## 3. Target Users

MedAtlas is a research platform. Users are people working *with* medical data, not patients seeking care
decisions.

| User | Description | What they need |
|---|---|---|
| **Medical-data researcher / analyst** | Studies documents and derived data to understand patterns, quality, or feasibility. | Reliable extraction, search, comparison, and the ability to inspect evidence. |
| **Reviewer / data curator** | Verifies and corrects AI-extracted data. | An efficient review workflow showing the source passage beside the extracted value. |
| **AI / ML engineer** | Builds and evaluates extraction, retrieval, and reasoning components. | Golden datasets, evaluation results, replaceable models, visibility into failures. |
| **Interoperability engineer** | Experiments with mapping data to and from standards such as FHIR. | Well-defined, inspectable structured data and mappings. |
| **Platform developer / maintainer** | Builds and extends MedAtlas itself. | A readable codebase, clear docs, synthetic data, and reproducible tests. |

Not target users: patients seeking diagnosis or advice, and clinicians using MedAtlas to decide on
patient care. See Non-Goals.

---

## 4. Primary Use Cases

1. **Ingest documents.** Bring synthetic or properly authorized medical documents into the platform and
   keep the original intact.
2. **Extract structured information.** Use AI-assisted methods to identify conditions, medications,
   lab results, procedures, dates, and similar facts, each linked to its source location.
3. **Normalize terminology.** Map extracted terms (e.g., abbreviations, local names, units) to standard
   concepts while keeping the original wording.
4. **Review and verify.** Let a human confirm, correct, or reject extracted items, with the history of
   changes preserved.
5. **Build a longitudinal view.** Assemble verified and unverified facts into a timeline of a subject's
   history, with state and uncertainty visible.
6. **Search and explore.** Find documents and facts by keyword, meaning, and structure, and
   see why a result matched.
7. **Ask evidence-grounded questions.** Pose research questions and receive answers that cite real
   evidence, or state clearly that evidence is insufficient.
8. **Evaluate AI behavior.** Measure extraction accuracy, retrieval quality, citation correctness, and
   hallucination, including adversarial cases, and track regressions over time.
9. **Generate synthetic data.** Produce realistic synthetic medical records to exercise all of the above
   without real patient data.
10. **Exchange data.** Experiment with importing and exporting via interoperability standards.

Use cases are listed in rough dependency order, not as a commitment to build all of them. Delivery order
is defined in `ROADMAP.md` (not yet written).

---

## 5. Core Workflows

These describe the product's intended end-to-end behavior at a conceptual level.

### 5.1 Document to verified data

```text
Document ingested
  -> Parsed into readable content with locations (page/section)
  -> AI-assisted extraction proposes facts
  -> Output parsed, schema-validated, domain-validated
  -> Facts stored with provenance and an "AI-extracted" state
  -> Terminology normalized (original wording kept)
  -> Human reviews: verify / correct / reject
  -> Fact reaches a verified (or rejected) state; history is preserved
```

### 5.2 Exploration

```text
User searches or opens a subject's timeline
  -> Sees facts ordered in time, each marked with state, source, and confidence
  -> Opens any fact to see the original passage and its processing history
  -> Filters by state (e.g., only human-verified)
```

### 5.3 Evidence-grounded question answering

```text
User asks a research question
  -> Relevant evidence is retrieved
  -> Answer is generated and labeled as AI-generated interpretation
  -> Every claim cites real evidence, or the answer states what is unknown or uncertain
  -> Unsupported claims are not presented
```

### 5.4 Evaluation loop

```text
Golden / synthetic dataset with known answers
  -> Run extraction / retrieval / QA components
  -> Compare with expected results; record metrics and failures
  -> Detect regressions when models, prompts, or code change
```

---

## 6. Important Domain Concepts

Definitions here are conceptual. Their exact representation is defined later in `DATA-MODEL.md`.

- **Subject.** The person (synthetic in development) that medical information is about. *(Term chosen
  over "patient" to keep the platform research-oriented; see Terminology.)*
- **Document.** An original source artifact (report, note, letter, lab report). Immutable once ingested.
- **Source location.** A precise position within a document (page, section, span) that supports a fact.
- **Fact.** A discrete piece of medical information about a subject, for example a diagnosis mentioned,
  a medication, a lab value, a procedure, or an event, with a time context where known.
- **Extraction.** The act of producing facts from a document, by an identifiable method (a specific
  model and prompt version, or a human).
- **Normalization.** Mapping a fact's wording to a standard concept, unit, or format, while retaining
  the original.
- **Provenance.** The recorded origin of a piece of information: document, location, method, model,
  prompt version, time, and verification history.
- **Evidence.** A source passage or fact that supports a statement. Distinct from the statement itself.
- **Verification state.** Where a fact stands: for example AI-extracted, normalized, human-verified,
  corrected, rejected. The exact states are defined in the data model.
- **Uncertainty / confidence.** Explicit representation of how sure the system or a reviewer is, and of
  ambiguity in the source.
- **Missing information.** Information expected or asked for but absent. It is recorded as unknown,
  never silently filled in.
- **Timeline.** A subject's facts arranged in time, with temporal relationships (before, after,
  during, ongoing) and their uncertainty.
- **Interpretation.** AI-generated summary or reasoning built on evidence. Always labeled as such, never
  stored as a verified fact.
- **Inference.** Information concluded rather than stated in a source. Labeled and kept apart from
  stated facts.
- **Golden dataset.** A synthetic or curated dataset with known correct answers for evaluating AI.

### Information categories

Every piece of information in MedAtlas must be identifiable as one of these categories (with
"Uncertain" and "Missing" able to combine with the others, see the note below), and the product must
make that visible:

| Category | Meaning |
|---|---|
| Source information | Original content as it appears in a document |
| AI-extracted | Proposed by an AI process; not yet verified |
| Normalized | Mapped to a standard form; original wording retained |
| Human-verified | Confirmed or corrected by a human reviewer |
| AI-generated interpretation | Summaries, answers, reasoning produced by AI |
| Inferred | Concluded from other information, not directly stated |
| Uncertain | Present but ambiguous or low confidence |
| Missing | Expected or asked for but not available |

Note: "Uncertain" and "Missing" describe the state of knowledge about a fact and can apply in addition
to the categories above (for example an AI-extracted fact can also be uncertain). The data model will
resolve this into separate dimensions (origin / verification / certainty); this document only requires
that each dimension be visible. See Section 13.

---

## 7. System Boundaries

### In scope (long term)

- Ingesting and preserving documents (synthetic in development).
- Extracting, normalizing, and storing structured facts with full provenance.
- Human verification and correction workflows.
- Timelines, search (keyword, semantic, hybrid), and exploration.
- Evidence-grounded AI answers with citations.
- Evaluation, adversarial testing, and synthetic data generation.
- Interoperability experiments (e.g., FHIR import/export).
- Replaceable AI providers and models.

### Out of scope / external

- Clinical systems of record. MedAtlas is not an EHR and does not replace one.
- Real-time clinical decision support at the point of care.
- Patient-facing care applications.
- Billing, scheduling, ordering, and other hospital operations.
- Training or hosting foundation models. MedAtlas uses models; it does not build them.
- Production handling of real patient data. Any such use would require its own explicit decision,
  security and privacy design, and legal review, and is not planned. See Assumptions.

### Interfaces to the outside

- **Inputs:** documents, synthetic datasets, interoperability payloads (later).
- **Outputs:** structured data, exports, evaluation reports.
- **External dependencies:** AI model providers (replaceable) and standard terminologies, each decided
  by ADR when introduced.

---

## 8. Medical Safety Boundaries

These are product-level commitments. They apply to every feature and every milestone.

1. MedAtlas **does not diagnose**, recommend or select treatment, prescribe, dose, triage, or make
   autonomous clinical decisions.
2. AI output is **never presented as verified fact**. It is labeled by origin and state.
3. Generated interpretations are clearly distinguished from source information and human-verified data.
4. Every AI-originated claim shown to a user can be traced to evidence, or is shown as unsupported.
5. **No fabricated evidence**: no invented citations, source locations, or supporting passages.
6. Uncertainty, ambiguity, and missing information are preserved and displayed, not hidden.
7. When asked for clinical advice (diagnosis, treatment, dosing), the system declines and explains that
   MedAtlas is a research platform, while still allowing it to show what the evidence in the documents says.
8. Development, test, demo, and example data are **synthetic only**. No real patient data in the repository.
9. Sensitive medical content is not written to logs or telemetry.
10. The user interface states plainly that outputs are for research and not for clinical use.

Describing what a document says (for example "the discharge summary lists metformin") is allowed.
Recommending what a person should do about it is not.

---

## 9. Explicit Non-Goals

MedAtlas will **not**:

- Diagnose conditions or suggest likely diagnoses for a person.
- Recommend, rank, or personalize treatments, medications, or doses.
- Act as a medical device or claim regulatory clearance.
- Replace clinician judgment or serve as a clinical system of record.
- Provide a patient-facing health or symptom-checker application.
- Operate autonomously on medical decisions.
- Train or fine-tune foundation models as a product goal.
- Be a generic CRUD admin tool for medical records.
- Chase breadth of features ahead of trustworthiness, provenance, and evaluation.
- Depend on one AI vendor or framework.
- Contain real patient data in development.

Non-goals can be revisited only through an explicit, documented decision.

---

## 10. Assumptions

1. *(assumption)* The platform is **research-oriented**; all development and demonstration use
   **synthetic data**. Real patient data is not in scope for the foreseeable future.
2. *(assumption)* Early input is **documents** (text-based first; scanned/OCR later), not live clinical
   feeds.
3. *(assumption)* Users are **trained researchers, reviewers, and engineers** who understand that
   outputs are not clinical advice.
4. *(assumption)* **English** is the first working language, but the product must not hard-wire
   language, locale, date, time, or number assumptions, so that other languages can be added.
5. *(assumption)* Early deployments are **single-organization / local** and not multi-tenant SaaS.
   Multi-tenancy and formal access control are decisions for later milestones.
6. *(assumption)* AI models are **imperfect and untrusted**; the system must work correctly *because* it
   assumes this, not despite it.
7. *(assumption)* Standard medical terminologies and interoperability standards will be adopted
   incrementally, with licensing and fit evaluated when introduced.
8. *(assumption)* No regulatory approval is sought; the platform is not positioned as a medical device.

---

## 11. Terminology

| Term | Meaning in MedAtlas |
|---|---|
| **Subject** | The (synthetic) person medical information is about. Used instead of "patient" to avoid implying care. |
| **Document** | An ingested original source artifact. |
| **Fact** | A discrete medical statement about a subject, with provenance. |
| **Extraction** | Producing facts from a document. |
| **Normalization** | Mapping to standard concepts/units while retaining the original. |
| **Provenance** | Recorded origin and processing history of information. |
| **Evidence** | Source material supporting a statement. |
| **Verification** | Human confirmation, correction, or rejection of a fact. |
| **Interpretation** | AI-generated reasoning or summary built on evidence. |
| **Inference** | A conclusion not directly stated in the source. |
| **Grounded** | Supported by cited, real evidence. |
| **Golden dataset** | Data with known correct answers used for evaluation. |
| **Synthetic data** | Artificially generated data containing no real person's information. |
| **Milestone** | A bounded unit of delivery, documented in `docs/milestones/`. |
| **ADR** | Architecture Decision Record, in `docs/adr/`. |
| **Research use** | Use for study, experimentation, and engineering, not for clinical decisions. |

The word **"patient"** is avoided in product language except where quoting source documents or standards.

---

## 12. Long-Term Product Direction

Direction, not a commitment or schedule. The order and scope are set in `ROADMAP.md` and by milestones.

1. **Trustworthy foundation.** Documents in, facts out, with provenance and a verification workflow.
2. **Structured understanding.** Terminology normalization, richer fact types, longitudinal timelines.
3. **Discovery.** Keyword, semantic, and hybrid search with explainable results.
4. **Reasoning with evidence.** Grounded question answering, temporal reasoning, and knowledge-graph
   exploration, always citing evidence.
5. **Automation under control.** Agentic workflows that act within explicit limits and leave an auditable trail.
6. **Measurement.** Evaluation, regression tracking, adversarial and red-team testing as first-class
   features, growing alongside every AI capability.
7. **Interoperability.** FHIR and related standards experiments, in both directions.

Throughout: synthetic data generation improves realism of testing, and each capability is built only
when its milestone arrives.

### What success looks like

- A reviewer can take any fact and see its source, method, model, and verification history in seconds.
- AI claims that cannot be grounded are visibly flagged rather than fluently asserted.
- Changing a model or prompt shows measurable effects on a defined evaluation suite.
- A new engineer can understand the product from the docs and trace the code that implements it.

---

## 13. Open Questions

Tracked here so they are surfaced, not silently decided. Each should be resolved by a documented decision.

1. **Fact categories as dimensions.** Section 6 lists eight categories, but "uncertain" and "missing"
   are orthogonal to origin and verification. The data model should settle on separate dimensions
   (e.g., origin, verification state, certainty). Resolved in `DATA-MODEL.md`.
2. **Subject identity.** How subjects are represented and how documents are linked to them. *(Partly
   resolved: documents whose subject is unclear are retained as unassigned and blocked from medical
   workflows; see DATA-MODEL 3.2a.)*
3. **Which fact types first.** Initial extraction scope (conditions, medications, labs, etc.) is a
   roadmap decision.
4. **Terminology choices.** Which standard vocabularies and how licensing is handled.
5. **Access control and multi-user model.** When and how users, roles, and audit become required.
6. **Real data.** Whether real or de-identified data is ever supported, and under what controls.
7. **Languages.** Which languages beyond English matter first for documents and UI.
