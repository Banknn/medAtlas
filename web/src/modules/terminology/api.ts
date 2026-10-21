import { api } from "@/core/api/client";
import { unwrap } from "@/core/api/problem";
import type { components } from "@/core/api/schema";

type Schemas = components["schemas"];

export type Mapping = Schemas["MappingResponse"];
export type MappingField = Mapping["field"];
export type MappingMethod = Mapping["method"];
/** What a person has done with a mapping. A mapping is never "corrected": a wrong one is rejected. */
export type MappingState = Mapping["verification_state"];
export type Concept = Schemas["ConceptResponse"];
export type ConceptEntry = Schemas["ConceptEntryResponse"];
export type ConceptDomain = Concept["domain"];
export type TerminologySystem = Schemas["TerminologySystemResponse"];
export type NormalizationRun = Schemas["ProcessingRunResponse"];
export type RunErrorCode = NonNullable<NormalizationRun["error_code"]>;
export type ReviewItem = Schemas["MappingReviewItemResponse"];
export type ReviewDetail = Schemas["MappingReviewDetailResponse"];
export type MappingDecision = Schemas["MappingDecisionResponse"];
export type MappingDecisionKind = MappingDecision["decision"];
export type MappingHistory = Schemas["MappingHistoryResponse"];

export const MAPPING_STATES: readonly MappingState[] = ["unverified", "verified", "rejected"];
export const MAPPING_FIELDS: readonly MappingField[] = [
  "condition_text",
  "observation_name",
  "observation_unit",
  "medication_substance",
];
export const CONCEPT_DOMAINS: readonly ConceptDomain[] = [
  "condition",
  "observation",
  "substance",
  "unit",
];

/** How many normalizations of one version the screen looks at. A version has few; it does not page. */
export const NORMALIZATION_HISTORY_LIMIT = 100;

/**
 * Ask for a version's facts to be normalized. The API queues a run for the background worker and
 * answers with it, or with the run that already exists for the same provider and model.
 */
export async function startNormalization(
  documentId: string,
  versionId: string,
): Promise<NormalizationRun> {
  return unwrap(
    await api.POST("/api/v1/documents/{document_id}/versions/{version_id}/normalize", {
      params: { path: { document_id: documentId, version_id: versionId } },
    }),
  );
}

/** Every normalization of a version, newest first. */
export async function listNormalizationRuns(versionId: string, signal?: AbortSignal) {
  const page = unwrap(
    await api.GET("/api/v1/processing-runs", {
      params: {
        query: {
          document_version_id: versionId,
          stage: "normalize",
          limit: NORMALIZATION_HISTORY_LIMIT,
        },
      },
      signal,
    }),
  );
  return page.items;
}

/**
 * A page of the mappings of a version's facts, in the order the facts were extracted. Mappings a
 * reviewer rejected, and those of rejected facts, are left out unless `includeRejected`.
 */
export async function listVersionMappings(
  documentId: string,
  versionId: string,
  cursor: string | undefined,
  includeRejected: boolean,
  signal?: AbortSignal,
) {
  return unwrap(
    await api.GET("/api/v1/documents/{document_id}/versions/{version_id}/mappings", {
      params: {
        path: { document_id: documentId, version_id: versionId },
        query: { cursor, include_rejected: includeRejected || undefined },
      },
      signal,
    }),
  );
}

/** The coding systems that are loaded. */
export async function listSystems(signal?: AbortSignal) {
  return unwrap(await api.GET("/api/v1/terminology/systems", { signal })).items;
}

/** A page of concepts whose code or wording contains `text`, optionally in one domain or system. */
export async function searchConcepts(
  filters: { text: string; domain: ConceptDomain | undefined; system: string | undefined },
  cursor: string | undefined,
  signal?: AbortSignal,
) {
  return unwrap(
    await api.GET("/api/v1/terminology/concepts", {
      params: {
        query: {
          q: filters.text || undefined,
          domain: filters.domain,
          system: filters.system,
          cursor,
        },
      },
      signal,
    }),
  );
}

/**
 * A page of the mappings in one state with the document each is from. In the `unverified` state this
 * is the mapping review queue.
 */
export async function listReviewMappings(
  state: MappingState,
  field: MappingField | undefined,
  cursor: string | undefined,
  signal?: AbortSignal,
) {
  return unwrap(
    await api.GET("/api/v1/review/mappings", {
      params: { query: { state, field, cursor } },
      signal,
    }),
  );
}

/** One mapping in any state, with the fact it is about and the words it came from. */
export async function getReviewMapping(mappingId: string, signal?: AbortSignal) {
  return unwrap(
    await api.GET("/api/v1/review/mappings/{mapping_id}", {
      params: { path: { mapping_id: mappingId } },
      signal,
    }),
  );
}

/** Every decision about a mapping, oldest first. */
export async function getMappingHistory(mappingId: string, signal?: AbortSignal) {
  return unwrap(
    await api.GET("/api/v1/mappings/{mapping_id}/history", {
      params: { path: { mapping_id: mappingId } },
      signal,
    }),
  );
}

/**
 * Record one decision. `expectedDecisionNumber` is the `decision_number` of the review item as the
 * reviewer saw it (null if nobody had decided): if someone decided meanwhile the API refuses with
 * `decision_conflict`, and the same request sent again after it succeeded is answered, not applied
 * twice.
 */
export async function decideMapping(
  mappingId: string,
  request: {
    decision: MappingDecisionKind;
    expectedDecisionNumber: number | null;
    reason?: string;
  },
) {
  return unwrap(
    await api.POST("/api/v1/mappings/{mapping_id}/decisions", {
      params: { path: { mapping_id: mappingId } },
      body: {
        decision: request.decision,
        expected_decision_number: request.expectedDecisionNumber,
        reason: request.reason ?? null,
      },
    }),
  );
}
