import { api } from "@/core/api/client";
import { unwrap } from "@/core/api/problem";
import type { components } from "@/core/api/schema";

export type ConditionFact = components["schemas"]["ConditionFactResponse"];
export type ObservationFact = components["schemas"]["ObservationFactResponse"];
export type MedicationFact = components["schemas"]["MedicationStatementFactResponse"];
/** A fact is one of three kinds, told apart by `fact_type`. */
export type Fact = ConditionFact | ObservationFact | MedicationFact;
export type FactType = Fact["fact_type"];
export type FactEvidence = components["schemas"]["FactEvidenceResponse"];
export type Temporal = components["schemas"]["TemporalResponse"];

export const FACT_TYPES: readonly FactType[] = ["condition", "observation", "medication_statement"];
export type ExtractionRun = components["schemas"]["ProcessingRunResponse"];
export type RunErrorCode = NonNullable<ExtractionRun["error_code"]>;

/** How many extractions of one version the screen looks at. A version has few; it does not page. */
export const EXTRACTION_HISTORY_LIMIT = 100;

/**
 * Ask for a version to be extracted. The API queues a run for the background worker and answers with
 * it, or with the run that already exists for the same parse, provider, and model.
 */
export async function startExtraction(
  documentId: string,
  versionId: string,
): Promise<ExtractionRun> {
  return unwrap(
    await api.POST("/api/v1/documents/{document_id}/versions/{version_id}/extract", {
      params: { path: { document_id: documentId, version_id: versionId } },
    }),
  );
}

/** Every extraction of a version, newest first. */
export async function listExtractionRuns(versionId: string, signal?: AbortSignal) {
  const page = unwrap(
    await api.GET("/api/v1/processing-runs", {
      params: {
        query: {
          document_version_id: versionId,
          stage: "extract",
          limit: EXTRACTION_HISTORY_LIMIT,
        },
      },
      signal,
    }),
  );
  return page.items;
}

/**
 * A page of the facts evidenced in a version, in the order they were extracted. With a type, only
 * facts of that type (and the cursor then counts only those).
 */
export async function listFacts(
  documentId: string,
  versionId: string,
  cursor: string | undefined,
  factType: FactType | undefined,
  signal?: AbortSignal,
) {
  return unwrap(
    await api.GET("/api/v1/documents/{document_id}/versions/{version_id}/facts", {
      params: {
        path: { document_id: documentId, version_id: versionId },
        query: { cursor, fact_type: factType },
      },
      signal,
    }),
  );
}

/**
 * Whether the document has a subject, which extraction needs. Asked of the API directly, not through the
 * documents module, because modules do not import each other's internals (ARCHITECTURE section 5).
 */
export async function getSubjectState(documentId: string, signal?: AbortSignal) {
  const document = unwrap(
    await api.GET("/api/v1/documents/{document_id}", {
      params: { path: { document_id: documentId } },
      signal,
    }),
  );
  return document.subject_state;
}
