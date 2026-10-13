import { api } from "@/core/api/client";
import { unwrap } from "@/core/api/problem";
import type { components } from "@/core/api/schema";

export type Fact = components["schemas"]["FactResponse"];
export type FactEvidence = components["schemas"]["FactEvidenceResponse"];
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

/** A page of the facts evidenced in a version, in the order they were extracted. */
export async function listFacts(
  documentId: string,
  versionId: string,
  cursor: string | undefined,
  signal?: AbortSignal,
) {
  return unwrap(
    await api.GET("/api/v1/documents/{document_id}/versions/{version_id}/facts", {
      params: { path: { document_id: documentId, version_id: versionId }, query: { cursor } },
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
