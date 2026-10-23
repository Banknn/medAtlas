import type { VerificationState } from "@/components/fact/types";
import { api } from "@/core/api/client";
import { unwrap } from "@/core/api/problem";
import type { components } from "@/core/api/schema";

export type SearchResults = components["schemas"]["SearchResponse"];
export type PassageHit = SearchResults["passages"]["items"][number];
export type FactHit = SearchResults["facts"]["items"][number];
export type SearchDocument = PassageHit["document"];
export type FactField = FactHit["matched_fields"][number]["field"];
export type Range = PassageHit["highlights"][number];
export type ChunkRun = components["schemas"]["ProcessingRunResponse"];
export type DocumentType = components["schemas"]["DocumentResponse"]["document_type"];

export const DOCUMENT_TYPES: readonly DocumentType[] = [
  "discharge_summary",
  "lab_report",
  "note",
  "letter",
  "other",
];

/** The most of each list one request returns; the API cuts the list there and says so. */
export const SEARCH_LIMIT = 20;
/** How many preparations of one version the screen looks at. A version has few; it does not page. */
export const RUN_HISTORY_LIMIT = 100;

/** What a search is narrowed to. Empty lists and no date mean "everything". */
export interface SearchQuery {
  q: string;
  documentTypes: readonly DocumentType[];
  /** Only these states of fact; nothing means every state but rejected, as the API's default view. */
  states: readonly VerificationState[];
  /** Days, `YYYY-MM-DD`. */
  from?: string;
  to?: string;
}

/**
 * The passages and the facts of one subject that contain the words of the query. A search is always
 * inside the subject named: there is no search across subjects.
 */
export async function searchSubject(subjectId: string, query: SearchQuery, signal?: AbortSignal) {
  return unwrap(
    await api.GET("/api/v1/subjects/{subject_id}/search", {
      params: {
        path: { subject_id: subjectId },
        query: {
          q: query.q,
          document_type: query.documentTypes.length > 0 ? [...query.documentTypes] : undefined,
          verification_state: query.states.length > 0 ? [...query.states] : undefined,
          date_from: query.from || undefined,
          date_to: query.to || undefined,
          limit: SEARCH_LIMIT,
        },
      },
      signal,
    }),
  );
}

/**
 * Ask for a version to be prepared for search. The API queues a run for the background worker and
 * answers with it, or with the run that already exists for the same parse.
 */
export async function startChunking(documentId: string, versionId: string): Promise<ChunkRun> {
  return unwrap(
    await api.POST("/api/v1/documents/{document_id}/versions/{version_id}/chunk", {
      params: { path: { document_id: documentId, version_id: versionId } },
    }),
  );
}

/** Every preparation of a version, newest first. */
export async function listChunkRuns(versionId: string, signal?: AbortSignal) {
  const page = unwrap(
    await api.GET("/api/v1/processing-runs", {
      params: {
        query: { document_version_id: versionId, stage: "chunk", limit: RUN_HISTORY_LIMIT },
      },
      signal,
    }),
  );
  return page.items;
}

/** Which subject a document has, if any: preparing for search needs one. */
export async function getDocumentSubject(documentId: string, signal?: AbortSignal) {
  const document = unwrap(
    await api.GET("/api/v1/documents/{document_id}", {
      params: { path: { document_id: documentId } },
      signal,
    }),
  );
  return { subjectId: document.subject_id ?? null };
}
