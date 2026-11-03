import type { VerificationState } from "@/components/fact/types";
import { api } from "@/core/api/client";
import { unwrap } from "@/core/api/problem";
import type { components } from "@/core/api/schema";

export type SearchResults = components["schemas"]["SearchResponse"];
/** The passages of a search by meaning also say how many are embedded, and by which embedder. */
export type SemanticPassages = components["schemas"]["SemanticPassageResultsResponse"];
/** The passages of a search by both methods: the same three fields, and hits of their own types. */
export type HybridPassages = components["schemas"]["HybridPassageResultsResponse"];
/**
 * A passage of any of the three answers. A hit of a search by both methods says `hybrid` and has
 * `contributions`; it has `highlights` and `matched_terms` only when the keyword method placed it.
 */
export type PassageHit = SearchResults["passages"]["items"][number];
export type FactHit = SearchResults["facts"]["items"][number];
export type SearchDocument = PassageHit["document"];
export type FactField = FactHit["matched_fields"][number]["field"];
export type Range = components["schemas"]["HighlightResponse"];
export type ChunkRun = components["schemas"]["ProcessingRunResponse"];
export type DocumentType = components["schemas"]["DocumentResponse"]["document_type"];

export const DOCUMENT_TYPES: readonly DocumentType[] = [
  "discharge_summary",
  "lab_report",
  "note",
  "letter",
  "other",
];

/** How passages are found. */
export type SearchMode = "keyword" | "semantic" | "hybrid";
export const SEARCH_MODES: readonly SearchMode[] = ["keyword", "semantic", "hybrid"];

/**
 * Whether these are the passages of a search that used the embedder, by meaning or by both methods
 * (only they carry a `coverage`).
 */
export function isSemantic(
  passages: SearchResults["passages"],
): passages is SemanticPassages | HybridPassages {
  return "coverage" in passages;
}

/**
 * Which answer this is. The passages of a search by meaning and of a search by both methods have the
 * same fields, so an answer with passages is told by its first hit; an empty one by the mode that
 * was asked for.
 */
export function answerMode(passages: SearchResults["passages"], asked: SearchMode): SearchMode {
  if (!isSemantic(passages)) return "keyword";
  const first = passages.items[0];
  if (first) return first.method === "hybrid" ? "hybrid" : "semantic";
  return asked === "hybrid" ? "hybrid" : "semantic";
}

/** The most of each list one request returns; the API cuts the list there and says so. */
export const SEARCH_LIMIT = 20;
/** How many preparations of one version the screen looks at. A version has few; it does not page. */
export const RUN_HISTORY_LIMIT = 100;

/** What a search is narrowed to. Empty lists and no date mean "everything". */
export interface SearchQuery {
  q: string;
  /** How passages are found; `keyword` when not given, as the API's default. */
  mode?: SearchMode;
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
          // Keyword mode sends no `mode`: the request is what it was before search by meaning.
          mode: query.mode && query.mode !== "keyword" ? query.mode : undefined,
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

/** Ask for a prepared version to be embedded (searched by meaning). The API queues a run. */
export async function startEmbedding(documentId: string, versionId: string): Promise<ChunkRun> {
  return unwrap(
    await api.POST("/api/v1/documents/{document_id}/versions/{version_id}/embed", {
      params: { path: { document_id: documentId, version_id: versionId } },
    }),
  );
}

/** Every embedding of a version, newest first. */
export async function listEmbedRuns(versionId: string, signal?: AbortSignal) {
  const page = unwrap(
    await api.GET("/api/v1/processing-runs", {
      params: {
        query: { document_version_id: versionId, stage: "embed", limit: RUN_HISTORY_LIMIT },
      },
      signal,
    }),
  );
  return page.items;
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
