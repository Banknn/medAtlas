import { api, apiUrl } from "@/core/api/client";
import { unwrap } from "@/core/api/problem";
import type { components } from "@/core/api/schema";
import { type UploadOptions, uploadForm } from "@/core/api/upload";

export type Document = components["schemas"]["DocumentResponse"];
export type DocumentVersion = components["schemas"]["DocumentVersionResponse"];
export type Assignment = components["schemas"]["AssignmentResponse"];
export type ProcessingRun = components["schemas"]["ProcessingRunResponse"];
export type Segment = components["schemas"]["SegmentResponse"];
export type RunErrorCode = NonNullable<ProcessingRun["error_code"]>;
export type DocumentType = Document["document_type"];
export type SubjectState = Document["subject_state"];
export type AssignmentAction = components["schemas"]["CreateAssignmentRequest"]["action"];

export const DOCUMENT_TYPES: readonly DocumentType[] = [
  "discharge_summary",
  "lab_report",
  "note",
  "letter",
  "other",
];

/** How many parses of one version the history shows. A version has few; it does not page. */
export const PARSE_HISTORY_LIMIT = 100;

/** How many subjects a picker loads. A picker is not a list: it does not page. */
export const SUBJECT_OPTIONS_LIMIT = 100;

export interface DocumentFilters {
  subjectId?: string;
  state?: SubjectState;
}

export async function listDocuments(
  filters: DocumentFilters,
  cursor: string | undefined,
  signal?: AbortSignal,
) {
  return unwrap(
    await api.GET("/api/v1/documents", {
      params: { query: { subject_id: filters.subjectId, subject_state: filters.state, cursor } },
      signal,
    }),
  );
}

export async function getDocument(documentId: string, signal?: AbortSignal) {
  return unwrap(
    await api.GET("/api/v1/documents/{document_id}", {
      params: { path: { document_id: documentId } },
      signal,
    }),
  );
}

export async function listVersions(documentId: string, signal?: AbortSignal) {
  const page = unwrap(
    await api.GET("/api/v1/documents/{document_id}/versions", {
      params: { path: { document_id: documentId } },
      signal,
    }),
  );
  return page.items;
}

export async function listAssignments(documentId: string, signal?: AbortSignal) {
  const page = unwrap(
    await api.GET("/api/v1/documents/{document_id}/assignments", {
      params: { path: { document_id: documentId } },
      signal,
    }),
  );
  return page.items;
}

export interface NewAssignment {
  action: AssignmentAction;
  subjectId: string;
  reason?: string;
}

export async function createAssignment(documentId: string, assignment: NewAssignment) {
  return unwrap(
    await api.POST("/api/v1/documents/{document_id}/assignments", {
      params: { path: { document_id: documentId } },
      body: {
        action: assignment.action,
        subject_id: assignment.subjectId,
        reason: assignment.reason,
      },
    }),
  );
}

/** A date a person recorded, with its precision (`{ value: "2024-03", precision: "month" }`). */
export type RecordedDate = NonNullable<DocumentVersion["document_date"]>;

export interface NewDocument {
  file: File;
  documentType: DocumentType;
  sourceDescription?: string;
  subjectId?: string;
  /** The document date as the uploader records it; left out when none was entered. */
  documentDate?: RecordedDate;
}

function appendDocumentDate(form: FormData, date: RecordedDate | undefined) {
  if (!date) return;
  form.append("document_date", date.value);
  form.append("document_date_precision", date.precision);
}

export async function uploadDocument(
  document: NewDocument,
  options: UploadOptions,
): Promise<Document> {
  const form = new FormData();
  form.append("file", document.file);
  form.append("document_type", document.documentType);
  if (document.sourceDescription) form.append("source_description", document.sourceDescription);
  if (document.subjectId) form.append("subject_id", document.subjectId);
  appendDocumentDate(form, document.documentDate);
  const result = await uploadForm<Document>(apiUrl("/api/v1/documents"), form, options);
  return result.data;
}

export interface UploadedVersion {
  version: DocumentVersion;
  /** False when the document already had exactly these bytes, so nothing was added. */
  created: boolean;
}

export async function uploadVersion(
  documentId: string,
  file: File,
  options: UploadOptions,
  documentDate?: RecordedDate,
): Promise<UploadedVersion> {
  const form = new FormData();
  form.append("file", file);
  appendDocumentDate(form, documentDate);
  const result = await uploadForm<DocumentVersion>(
    apiUrl(`/api/v1/documents/${documentId}/versions`),
    form,
    options,
  );
  return { version: result.data, created: result.status === 201 };
}

/** Where the original bytes of a version can be downloaded. */
export function contentUrl(documentId: string, versionId: string): string {
  return apiUrl(`/api/v1/documents/${documentId}/versions/${versionId}/content`);
}

export async function listSubjectOptions(signal?: AbortSignal) {
  const page = unwrap(
    await api.GET("/api/v1/subjects", {
      params: { query: { limit: SUBJECT_OPTIONS_LIMIT } },
      signal,
    }),
  );
  return { subjects: page.items, truncated: page.next_cursor !== null };
}

/** What a subject is for (`research` or `evaluation`): an evaluation subject's documents are frozen. */
export async function getSubjectPurpose(subjectId: string, signal?: AbortSignal) {
  const subject = unwrap(
    await api.GET("/api/v1/subjects/{subject_id}", {
      params: { path: { subject_id: subjectId } },
      signal,
    }),
  );
  return subject.purpose;
}

export async function getVersion(documentId: string, versionId: string, signal?: AbortSignal) {
  return unwrap(
    await api.GET("/api/v1/documents/{document_id}/versions/{version_id}", {
      params: { path: { document_id: documentId, version_id: versionId } },
      signal,
    }),
  );
}

/**
 * Ask for a version to be parsed. The API queues a run for the background worker and answers with it,
 * or answers with the run that already exists for the same parser (queued, running, or finished).
 */
export async function startParse(documentId: string, versionId: string): Promise<ProcessingRun> {
  return unwrap(
    await api.POST("/api/v1/documents/{document_id}/versions/{version_id}/parse", {
      params: { path: { document_id: documentId, version_id: versionId } },
    }),
  );
}

/** Every parse of a version, newest first. */
export async function listParseRuns(versionId: string, signal?: AbortSignal) {
  const page = unwrap(
    await api.GET("/api/v1/processing-runs", {
      params: {
        query: { document_version_id: versionId, stage: "parse", limit: PARSE_HISTORY_LIMIT },
      },
      signal,
    }),
  );
  return page.items;
}

/**
 * A page of a parse's segments. Without `parseRunId` the API answers with the latest successful
 * parse; the response says which run it was.
 */
export async function listSegments(
  documentId: string,
  versionId: string,
  parseRunId: string | undefined,
  cursor: string | undefined,
  signal?: AbortSignal,
) {
  return unwrap(
    await api.GET("/api/v1/documents/{document_id}/versions/{version_id}/segments", {
      params: {
        path: { document_id: documentId, version_id: versionId },
        query: { parse_run_id: parseRunId, cursor },
      },
      signal,
    }),
  );
}
