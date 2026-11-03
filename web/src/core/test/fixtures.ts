import type { components } from "@/core/api/schema";
import { API_ORIGIN } from "./server";

type Schemas = components["schemas"];

/** An API URL as the tests' MSW server sees it. */
export const apiPath = (path: string): string => `${API_ORIGIN}${path}`;

/** A page of a paged list, as the API returns it. */
export function page<T>(items: T[], nextCursor: string | null = null) {
  return { items, next_cursor: nextCursor };
}

// All of this is synthetic: invented labels, filenames, and timestamps.

export function subject(overrides: Partial<Schemas["SubjectResponse"]> = {}) {
  return {
    id: "s-1",
    display_label: "SYN-0001",
    is_synthetic: true,
    purpose: "research" as const,
    recorded_sex: null,
    birth_date: null,
    synthetic_batch_id: null,
    created_at: "2026-10-03T09:00:00Z",
    ...overrides,
  } satisfies Schemas["SubjectResponse"];
}

export function syntheticBatch(overrides: Partial<Schemas["SyntheticBatchResponse"]> = {}) {
  return {
    id: "b-1",
    label: "generated-template-v1-seed1-3x4-noise1-evaluation",
    source: "generated" as const,
    purpose: "evaluation" as const,
    created_at: "2026-10-23T09:00:00Z",
    generator: "template",
    generator_version: 1,
    seed: 1,
    subject_count: 3,
    documents_per_subject: 4,
    noise_level: 1,
    dataset_hash: "a".repeat(64),
    subjects: 3,
    documents: 12,
    complete: true,
    ...overrides,
  } satisfies Schemas["SyntheticBatchResponse"];
}

export function version(overrides: Partial<Schemas["DocumentVersionResponse"]> = {}) {
  return {
    id: "v-1",
    document_id: "d-1",
    version_number: 1,
    content_hash: "a3f5c1d2e4b6a8c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4",
    media_type: "text/plain" as const,
    size_bytes: 12_400,
    original_filename: "discharge-summary.txt",
    ingested_at: "2026-10-03T10:00:00Z",
    ingested_by: "u-1",
    document_date: null as Schemas["DocumentVersionResponse"]["document_date"],
    ...overrides,
  } satisfies Schemas["DocumentVersionResponse"];
}

export function document(overrides: Partial<Schemas["DocumentResponse"]> = {}) {
  return {
    id: "d-1",
    subject_id: null,
    subject_display_label: null,
    subject_state: "unassigned" as const,
    document_type: "discharge_summary" as const,
    source_description: null,
    is_synthetic: true,
    synthetic_batch_id: null,
    created_at: "2026-10-03T10:00:00Z",
    version_count: 1,
    latest_version: version(),
    ...overrides,
  } satisfies Schemas["DocumentResponse"];
}

export function assignment(overrides: Partial<Schemas["AssignmentResponse"]> = {}) {
  return {
    id: "a-1",
    document_id: "d-1",
    action: "assign" as const,
    previous_subject_id: null,
    previous_subject_display_label: null,
    subject_id: "s-1",
    subject_display_label: "SYN-0001",
    assigned_by: "u-1",
    assigned_at: "2026-10-03T11:00:00Z",
    reason: null,
    ...overrides,
  } satisfies Schemas["AssignmentResponse"];
}

export function processingRun(overrides: Partial<Schemas["ProcessingRunResponse"]> = {}) {
  return {
    id: "r-1",
    stage: "parse" as const,
    document_version_id: "v-1",
    status: "succeeded" as const,
    attempt: 1,
    retry_of_run_id: null,
    component_name: "plain_text",
    component_version: "1",
    queued_at: "2026-10-13T09:00:00Z",
    started_at: "2026-10-13T09:00:01Z",
    finished_at: "2026-10-13T09:00:02Z",
    error_code: null,
    parent_run_id: null,
    provider: null,
    model: null,
    proposals_accepted: null,
    proposals_corroborated: null,
    proposals_rejected: null,
    ...overrides,
  } satisfies Schemas["ProcessingRunResponse"];
}

/** A run still waiting for the worker: it has not started or finished. */
export function queuedRun(overrides: Partial<Schemas["ProcessingRunResponse"]> = {}) {
  return processingRun({ status: "queued", started_at: null, finished_at: null, ...overrides });
}

export function failedRun(overrides: Partial<Schemas["ProcessingRunResponse"]> = {}) {
  return processingRun({ status: "failed", error_code: "internal_error", ...overrides });
}

export function segment(overrides: Partial<Schemas["SegmentResponse"]> = {}) {
  return {
    id: "seg-1",
    kind: "paragraph" as const,
    ordinal: 1,
    path: "p1",
    parent_id: null,
    text: "First paragraph.",
    ...overrides,
  } satisfies Schemas["SegmentResponse"];
}

/** The body of an RFC 9457 problem response the way the API sends it. */
export function problem(status: number, code: string) {
  return { type: "about:blank", title: "Server wording", status, code };
}

/** An extraction run that finished, with the counts it reports. */
export function extractionRun(overrides: Partial<Schemas["ProcessingRunResponse"]> = {}) {
  return processingRun({
    id: "x-1",
    stage: "extract",
    component_name: "extract_conditions",
    component_version: "1",
    parent_run_id: "r-1",
    provider: "replay",
    model: "recorded-model-1",
    proposals_accepted: 2,
    proposals_corroborated: 0,
    proposals_rejected: 1,
    ...overrides,
  });
}

export function factEvidence(overrides: Partial<Schemas["FactEvidenceResponse"]> = {}) {
  return {
    id: "e-1",
    role: "supports" as const,
    processing_run_id: "x-1",
    segment_id: "seg-1",
    segment_path: "p1",
    parse_run_id: "r-1",
    start_offset: 16,
    end_offset: 40,
    quote: "type 2 diabetes mellitus",
    segment_text: "The patient has type 2 diabetes mellitus and no chest pain.",
    ...overrides,
  } satisfies Schemas["FactEvidenceResponse"];
}

/** A condition as M5a stored it (found by `extract_conditions`), in the shape the API still gives it. */
export function fact(overrides: Partial<Schemas["ConditionFactResponse"]> = {}) {
  return {
    id: "f-1",
    subject_id: "s-1",
    fact_type: "condition" as const,
    origin: "ai_extracted" as const,
    verification_state: "unverified" as const,
    certainty: "stated" as const,
    polarity: "affirmed" as const,
    experiencer: "subject" as const,
    modality: "actual" as const,
    condition_text: "type 2 diabetes mellitus",
    revision_number: 1,
    created_at: "2026-10-13T09:05:00Z",
    producer: {
      run_id: "x-1",
      component_name: "extract_conditions",
      component_version: "1",
      provider: "replay",
      model: "recorded-model-1",
      finished_at: "2026-10-13T09:05:00Z",
    },
    evidence: [factEvidence()],
    ...overrides,
  } satisfies Schemas["ConditionFactResponse"];
}

const OBSERVATION_TEXT = "Collected 2024-03-04. Haemoglobin 118 g/L 120 - 155 Low";

/** The time of an observation or a medication statement, "stated" by default. */
export function temporal(overrides: Partial<Schemas["TemporalResponse"]> = {}) {
  return {
    basis: "stated_date" as const,
    certainty: "stated" as const,
    phrase: "2024-03-04",
    phrase_evidence_id: "e-time",
    start: { value: "2024-03-04", precision: "day" as const },
    end: { value: "2024-03-04", precision: "day" as const },
    precision: "day" as const,
    anchor: null,
    resolver_version: "1",
    ...overrides,
  } satisfies Schemas["TemporalResponse"];
}

/** An observation as `extract_facts` stores it, with the evidence of its time. */
export function observationFact(overrides: Partial<Schemas["ObservationFactResponse"]> = {}) {
  return {
    id: "f-2",
    subject_id: "s-1",
    fact_type: "observation" as const,
    origin: "ai_extracted" as const,
    verification_state: "unverified" as const,
    certainty: "stated" as const,
    polarity: "affirmed" as const,
    experiencer: "subject" as const,
    modality: "actual" as const,
    name: "Haemoglobin",
    value_text: "118",
    value_numeric: "118",
    unit: "g/L",
    reference_range: "120 - 155",
    flag: "Low",
    temporal: temporal(),
    revision_number: 1,
    created_at: "2026-10-14T09:05:00Z",
    producer: {
      run_id: "x-2",
      component_name: "extract_facts",
      component_version: "1",
      provider: "replay",
      model: "recorded-model-1",
      finished_at: "2026-10-14T09:05:00Z",
    },
    evidence: [
      factEvidence({
        id: "e-2",
        processing_run_id: "x-2",
        quote: "Haemoglobin 118 g/L 120 - 155 Low",
        segment_text: OBSERVATION_TEXT,
        start_offset: 22,
        end_offset: 55,
      }),
      factEvidence({
        id: "e-time",
        role: "context",
        processing_run_id: "x-2",
        quote: "Collected 2024-03-04",
        segment_text: OBSERVATION_TEXT,
        start_offset: 0,
        end_offset: 20,
      }),
    ],
    ...overrides,
  } satisfies Schemas["ObservationFactResponse"];
}

/** A medication statement as `extract_facts` stores it: information from a document, not an order. */
export function medicationFact(
  overrides: Partial<Schemas["MedicationStatementFactResponse"]> = {},
) {
  return {
    id: "f-3",
    subject_id: "s-1",
    fact_type: "medication_statement" as const,
    origin: "ai_extracted" as const,
    verification_state: "unverified" as const,
    certainty: "stated" as const,
    polarity: "affirmed" as const,
    experiencer: "subject" as const,
    modality: "actual" as const,
    substance: "Metformin",
    dose: "500 mg",
    route: "orally",
    frequency: "twice daily",
    status: "taking" as const,
    status_text: "resumed",
    temporal: temporal({
      basis: "not_stated",
      certainty: "unknown",
      phrase: null,
      phrase_evidence_id: null,
      start: null,
      end: null,
      precision: null,
    }),
    revision_number: 1,
    created_at: "2026-10-14T09:05:00Z",
    producer: {
      run_id: "x-2",
      component_name: "extract_facts",
      component_version: "1",
      provider: "replay",
      model: "recorded-model-1",
      finished_at: "2026-10-14T09:05:00Z",
    },
    evidence: [
      factEvidence({
        id: "e-3",
        processing_run_id: "x-2",
        quote: "Metformin 500 mg orally twice daily (resumed)",
        segment_text: "Metformin 500 mg orally twice daily (resumed)",
        start_offset: 0,
        end_offset: 45,
      }),
    ],
    ...overrides,
  } satisfies Schemas["MedicationStatementFactResponse"];
}

/** A normalization run that finished, with the counts it reports. */
export function normalizationRun(overrides: Partial<Schemas["ProcessingRunResponse"]> = {}) {
  return processingRun({
    id: "n-1",
    stage: "normalize",
    component_name: "normalize_terms",
    component_version: "1",
    parent_run_id: null,
    provider: "replay",
    model: "recorded-model-1",
    proposals_accepted: 4,
    proposals_corroborated: 0,
    proposals_rejected: 0,
    ...overrides,
  });
}

/** A concept of the local sample system (codes invented for MedAtlas, standing for no standard). */
export function concept(overrides: Partial<Schemas["ConceptResponse"]> = {}) {
  return {
    id: "c-1",
    system: {
      code: "medatlas-sample",
      version: "1",
      name: "MedAtlas sample concepts (local, not a standard)",
      kind: "local_sample" as const,
    },
    code: "COND-T2DM",
    display: "Type 2 diabetes mellitus",
    domain: "condition" as const,
    ...overrides,
  } satisfies Schemas["ConceptResponse"];
}

/** A mapping of a condition's wording to the sample concept, found by the same words, unverified. */
export function mapping(overrides: Partial<Schemas["MappingResponse"]> = {}) {
  return {
    id: "m-1",
    fact_id: "f-1",
    fact_type: "condition" as const,
    revision_number: 1,
    field: "condition_text" as const,
    source_text: "type 2 diabetes mellitus",
    concept: concept(),
    method: "exact" as const,
    verification_state: "unverified" as const,
    created_at: "2026-10-20T09:05:00Z",
    run: {
      run_id: "n-1",
      component_name: "normalize_terms",
      component_version: "1",
      provider: "replay",
      model: "recorded-model-1",
      finished_at: "2026-10-20T09:05:00Z",
    },
    quantity: null as Schemas["MappingResponse"]["quantity"],
    current_revision_number: 1,
    ...overrides,
  } satisfies Schemas["MappingResponse"];
}

export function terminologySystem(overrides: Partial<Schemas["TerminologySystemResponse"]> = {}) {
  return {
    id: "sys-1",
    code: "medatlas-sample",
    version: "1",
    name: "MedAtlas sample concepts (local, not a standard)",
    kind: "local_sample" as const,
    license_note: "Invented for MedAtlas demonstration and tests; it stands for no standard.",
    loaded_at: "2026-10-20T08:00:00Z",
    concept_count: 47,
    ...overrides,
  } satisfies Schemas["TerminologySystemResponse"];
}

export function conceptEntry(
  overrides: Partial<Schemas["ConceptEntryResponse"]> = {},
): Schemas["ConceptEntryResponse"] {
  return { concept: concept(), synonyms: ["T2DM", "type 2 diabetes"], ...overrides };
}

const COURSE_TEXT = "Appendectomy in 1989. Admitted: 2024-03-04.";

/** A procedure as `extract_facts` v2 stores it: what a document says was done, never an order. */
export function procedureFact(overrides: Partial<Schemas["ProcedureFactResponse"]> = {}) {
  return {
    id: "f-4",
    subject_id: "s-1",
    fact_type: "procedure" as const,
    origin: "ai_extracted" as const,
    verification_state: "unverified" as const,
    certainty: "stated" as const,
    polarity: "affirmed" as const,
    experiencer: "subject" as const,
    modality: "historical" as const,
    procedure_text: "Appendectomy",
    temporal: temporal({
      phrase: "in 1989",
      phrase_evidence_id: "e-time-4",
      start: { value: "1989", precision: "year" },
      end: { value: "1989", precision: "year" },
      precision: "year",
    }),
    revision_number: 1,
    created_at: "2026-10-22T09:05:00Z",
    producer: {
      run_id: "x-4",
      component_name: "extract_facts",
      component_version: "2",
      provider: "replay",
      model: "recorded-model-1",
      finished_at: "2026-10-22T09:05:00Z",
    },
    evidence: [
      factEvidence({
        id: "e-4",
        processing_run_id: "x-4",
        quote: "Appendectomy in 1989",
        segment_text: COURSE_TEXT,
        start_offset: 0,
        end_offset: 20,
      }),
      factEvidence({
        id: "e-time-4",
        role: "context",
        processing_run_id: "x-4",
        quote: "in 1989",
        segment_text: COURSE_TEXT,
        start_offset: 13,
        end_offset: 20,
      }),
    ],
    ...overrides,
  } satisfies Schemas["ProcedureFactResponse"];
}

/** An event as `extract_facts` v2 stores it: an admission, a discharge, a visit, in the document's words. */
export function eventFact(overrides: Partial<Schemas["EventFactResponse"]> = {}) {
  return {
    id: "f-5",
    subject_id: "s-1",
    fact_type: "event" as const,
    origin: "ai_extracted" as const,
    verification_state: "unverified" as const,
    certainty: "stated" as const,
    polarity: "affirmed" as const,
    experiencer: "subject" as const,
    modality: "actual" as const,
    event_text: "Admitted",
    temporal: temporal({ phrase_evidence_id: "e-time-5" }),
    revision_number: 1,
    created_at: "2026-10-22T09:05:01Z",
    producer: {
      run_id: "x-4",
      component_name: "extract_facts",
      component_version: "2",
      provider: "replay",
      model: "recorded-model-1",
      finished_at: "2026-10-22T09:05:00Z",
    },
    evidence: [
      factEvidence({
        id: "e-5",
        processing_run_id: "x-4",
        quote: "Admitted: 2024-03-04",
        segment_text: COURSE_TEXT,
        start_offset: 22,
        end_offset: 42,
      }),
      factEvidence({
        id: "e-time-5",
        role: "context",
        processing_run_id: "x-4",
        quote: "2024-03-04",
        segment_text: COURSE_TEXT,
        start_offset: 32,
        end_offset: 42,
      }),
    ],
    ...overrides,
  } satisfies Schemas["EventFactResponse"];
}

type TimelineFact =
  | ReturnType<typeof fact>
  | ReturnType<typeof observationFact>
  | ReturnType<typeof medicationFact>
  | ReturnType<typeof procedureFact>
  | ReturnType<typeof eventFact>;

/** A fact on the timeline: where it sits, and the document it is in. */
export function timelineItem(
  timelineFact: TimelineFact,
  placement: Schemas["TimelinePlacementResponse"] = { kind: "dated", undated_reason: null },
  overrides: Partial<Schemas["TimelineDocumentResponse"]> = {},
) {
  return {
    placement,
    document: {
      document_id: "d-1",
      version_id: "v-1",
      file_name: "discharge.txt",
      document_type: "discharge_summary",
      ...overrides,
    },
    fact: timelineFact,
  } satisfies Schemas["TimelineItemResponse"];
}

/** The answer of the timeline endpoint. `total` defaults to the number of items. */
export function timelineResponse(
  items: ReturnType<typeof timelineItem>[],
  overrides: Partial<Schemas["TimelineResponse"]> = {},
) {
  return {
    subject_id: "s-1",
    items,
    total: items.length,
    truncated: false,
    ...overrides,
  } satisfies Schemas["TimelineResponse"];
}

// --- the provenance view and the data-health report (M9) ---------------------------------------

/** A recorded model call as the provenance view shows it: a record, never a payload. */
export function provenanceCall(overrides: Partial<Schemas["ProvenanceCallResponse"]> = {}) {
  return {
    id: "c-1",
    attempt: 1,
    retry_of_invocation_id: null,
    outcome: "ok" as const,
    reason_codes: [] as string[],
    input_tokens: 412,
    output_tokens: 96,
    latency_ms: 1830,
    payload_state: "retained" as const,
    created_at: "2026-10-13T09:04:58Z",
    ...overrides,
  } satisfies Schemas["ProvenanceCallResponse"];
}

/** An extraction run that found a fact: the one that created it unless `is_producer` is false. */
export function provenanceRun(overrides: Partial<Schemas["ProvenanceRunResponse"]> = {}) {
  return {
    run_id: "x-1",
    stage: "extract" as const,
    is_producer: true,
    component_name: "extract_facts",
    component_version: "2",
    status: "succeeded" as const,
    error_code: null,
    queued_at: "2026-10-13T09:04:50Z",
    started_at: "2026-10-13T09:04:55Z",
    finished_at: "2026-10-13T09:05:00Z",
    provider: "replay",
    model: "recorded-model-1",
    prompt: { name: "extract_facts", version: 2 },
    proposals_accepted: 3,
    proposals_corroborated: 0,
    proposals_rejected: 1,
    evidence_ids: ["e-1"],
    parse: {
      run_id: "r-1",
      component_name: "plain_text",
      component_version: "1",
      status: "succeeded" as const,
      finished_at: "2026-10-13T09:00:00Z",
    },
    calls_total: 2,
    calls: [provenanceCall()],
    ...overrides,
  } satisfies Schemas["ProvenanceRunResponse"];
}

export function decisionRecord(overrides: Partial<Schemas["DecisionResponse"]> = {}) {
  return {
    id: "dec-1",
    fact_id: "f-1",
    decision_number: 1,
    decision: "verify" as const,
    from_state: "unverified" as const,
    to_state: "verified" as const,
    revision_number: 1,
    reviewer_id: "u-1",
    reviewer_label: "Local user",
    reason: null,
    decided_at: "2026-10-14T09:00:00Z",
    ...overrides,
  } satisfies Schemas["DecisionResponse"];
}

export function revisionRecord(overrides: Partial<Schemas["RevisionResponse"]> = {}) {
  return {
    revision_number: 1,
    created_at: "2026-10-13T09:05:00Z",
    written_by: "extraction" as const,
    run_id: "x-1",
    reviewer_id: null,
    content: {
      fact_type: "condition" as const,
      condition_text: "type 2 diabetes mellitus",
      polarity: "affirmed" as const,
      experiencer: "subject" as const,
      modality: "actual" as const,
      certainty: "stated" as const,
    },
    ...overrides,
  } satisfies Schemas["RevisionResponse"];
}

/** The provenance of a condition found by one run, with nothing decided yet. */
export function provenance(overrides: Partial<Schemas["FactProvenanceResponse"]> = {}) {
  return {
    fact: fact({
      producer: { ...fact().producer, component_name: "extract_facts", component_version: "2" },
    }),
    document: {
      document_id: "d-1",
      version_id: "v-1",
      version_number: 1,
      file_name: "discharge.txt",
      document_type: "discharge_summary" as const,
      content_hash: "a3f5c1d2e4b6a8c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4",
      ingested_at: "2026-10-03T10:00:00Z",
    },
    history: { decisions: [] as Schemas["DecisionResponse"][], revisions: [revisionRecord()] },
    runs: [provenanceRun()],
    ...overrides,
  } satisfies Schemas["FactProvenanceResponse"];
}

type CheckResult = Schemas["IntegrityCheckResponse"];

/** One check of the report, passed unless told otherwise. */
export function integrityCheck(code: string, overrides: Partial<CheckResult> = {}): CheckResult {
  const group = code.split(".")[0] as CheckResult["group"];
  return {
    code,
    group,
    unit: "facts",
    status: "passed",
    not_run_reason: null,
    examined: 5,
    violations: 0,
    listed: [],
    ...overrides,
  };
}

export const CHECK_CODES_FOR_TESTS = [
  "quote.span_text",
  "references.evidence_targets",
  "references.span_segment",
  "references.segment_source",
  "references.run_inputs",
  "references.decision_targets",
  "references.revision_content",
  "references.content_revision",
  "references.invocation_targets",
  "references.unused_span",
  "completeness.fact_producer",
  "completeness.first_revision",
  "completeness.fact_support",
  "completeness.evidence_scope",
  "completeness.evidence_call",
  "completeness.time_context",
  "state.latest_decision",
  "state.decision_chain",
  "state.revision_numbers",
  "state.correction_decision",
  "state.payload",
] as const;

/** A report in which every check passed, unless some are replaced. */
export function integrityReport(
  replaced: Record<string, Partial<CheckResult>> = {},
  overrides: Partial<Schemas["IntegrityReportResponse"]> = {},
): Schemas["IntegrityReportResponse"] {
  const checks = CHECK_CODES_FOR_TESTS.map((code) => integrityCheck(code, replaced[code]));
  const status = checks.some((c) => c.status === "failed")
    ? "failed"
    : checks.some((c) => c.status === "not_run")
      ? "not_run"
      : "passed";
  return {
    status,
    checked_at: "2026-10-22T09:00:00Z",
    limit: 20,
    checks,
    not_covered: ["concept_mappings", "stored_bytes", "segment_text"],
    ...overrides,
  };
}

// --- keyword search (M11) -----------------------------------------------------------------------

/** The document version a search hit is in. */
export function searchDocument(overrides: Partial<Schemas["SearchDocumentResponse"]> = {}) {
  return {
    document_id: "d-1",
    version_id: "v-1",
    version_number: 1,
    file_name: "discharge-summary.txt",
    document_type: "discharge_summary",
    document_date: null,
    ...overrides,
  } satisfies Schemas["SearchDocumentResponse"];
}

/** A passage that contains the words searched for, with its matched words marked as ranges. */
export function passageHit(overrides: Partial<Schemas["PassageHitResponse"]> = {}) {
  return {
    chunk_id: "c-1",
    method: "keyword" as const,
    score: 0.42,
    text: "Admitted with chest pain on exertion.",
    highlights: [{ start: 14, end: 24 }],
    matched_terms: ["chest", "pain"],
    segment_id: "seg-1",
    segment_path: "s1/p2",
    segment_ordinal: 2,
    start_offset: 0,
    end_offset: 37,
    document: searchDocument(),
    ...overrides,
  } satisfies Schemas["PassageHitResponse"];
}

/** A fact that contains the words searched for; its own state and attributes come with it. */
export function factHit(overrides: Partial<Schemas["FactHitResponse"]> = {}) {
  return {
    method: "keyword" as const,
    score: 0.3,
    fact: fact(),
    matched_fields: [
      { field: "condition_text" as const, text: "type 2 diabetes mellitus", highlights: [] },
    ],
    matched_terms: ["diabetes"],
    document: searchDocument(),
    ...overrides,
  } satisfies Schemas["FactHitResponse"];
}

/** What a search answers with: the two lists, never merged. */
export function searchResults(
  passages: Schemas["PassageHitResponse"][] = [],
  facts: Schemas["FactHitResponse"][] = [],
  overrides: { passagesTotal?: number; factsTotal?: number } = {},
) {
  const passagesTotal = overrides.passagesTotal ?? passages.length;
  const factsTotal = overrides.factsTotal ?? facts.length;
  return {
    subject_id: "s-1",
    passages: { items: passages, total: passagesTotal, truncated: passagesTotal > passages.length },
    facts: { items: facts, total: factsTotal, truncated: factsTotal > facts.length },
  } satisfies Schemas["SearchResponse"];
}

/** What a search by meaning answers with: the passages carry a coverage and the embedder. */
export function semanticResults(
  passages: Schemas["PassageHitResponse"][] = [],
  facts: Schemas["FactHitResponse"][] = [],
  overrides: { embedded?: number; notEmbedded?: number } = {},
) {
  const embedded = overrides.embedded ?? passages.length;
  return {
    subject_id: "s-1",
    passages: {
      items: passages,
      total: embedded,
      truncated: embedded > passages.length,
      coverage: { embedded, not_embedded: overrides.notEmbedded ?? 0 },
      embedder: { provider: "fake-embedding", model: "fake-char-pattern@1" },
      test_only: true,
    },
    facts: { items: facts, total: facts.length, truncated: false },
  } satisfies Schemas["SearchResponse"];
}

/** A passage found by meaning: a similarity, no marked words. */
export function semanticHit(overrides: Partial<Schemas["PassageHitResponse"]> = {}) {
  return passageHit({
    method: "semantic",
    score: 0.912345,
    highlights: [],
    matched_terms: [],
    ...overrides,
  });
}

/** A passage of a search by both methods that the keyword method placed (and meaning may have too). */
export function hybridHit(overrides: Partial<Schemas["HybridPassageHitResponse"]> = {}) {
  return {
    chunk_id: "c-1",
    method: "hybrid" as const,
    score: 0.032266,
    text: "Admitted with chest pain on exertion.",
    segment_id: "seg-1",
    segment_path: "s1/p2",
    segment_ordinal: 2,
    start_offset: 0,
    end_offset: 37,
    document: searchDocument(),
    contributions: [
      { method: "keyword" as const, rank: 1, score: 0.42 },
      { method: "semantic" as const, rank: 2, score: 0.912345 },
    ],
    highlights: [{ start: 14, end: 24 }],
    matched_terms: ["chest", "pain"],
    ...overrides,
  } satisfies Schemas["HybridPassageHitResponse"];
}

/** A passage of a search by both methods that only meaning placed: no highlights, no matched terms. */
export function hybridMeaningHit(
  overrides: Partial<Schemas["HybridSemanticOnlyPassageHitResponse"]> = {},
) {
  return {
    chunk_id: "c-2",
    method: "hybrid" as const,
    score: 0.016129,
    text: "Swelling of both ankles.",
    segment_id: "seg-2",
    segment_path: "s1/p3",
    segment_ordinal: 3,
    start_offset: 0,
    end_offset: 24,
    document: searchDocument(),
    contributions: [{ method: "semantic" as const, rank: 3, score: 0.5 }],
    ...overrides,
  } satisfies Schemas["HybridSemanticOnlyPassageHitResponse"];
}

/** What a search by both methods answers with; `total` is the passages the fusion considered. */
export function hybridResults(
  passages: (
    | Schemas["HybridPassageHitResponse"]
    | Schemas["HybridSemanticOnlyPassageHitResponse"]
  )[] = [],
  facts: Schemas["FactHitResponse"][] = [],
  overrides: { total?: number; embedded?: number; notEmbedded?: number } = {},
) {
  const total = overrides.total ?? passages.length;
  return {
    subject_id: "s-1",
    passages: {
      items: passages,
      total,
      truncated: total > passages.length,
      coverage: {
        embedded: overrides.embedded ?? passages.length,
        not_embedded: overrides.notEmbedded ?? 0,
      },
      embedder: { provider: "fake-embedding", model: "fake-char-pattern@1" },
      test_only: true,
    },
    facts: { items: facts, total: facts.length, truncated: false },
  } satisfies Schemas["SearchResponse"];
}
