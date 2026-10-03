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

/** The body of an RFC 9457 problem response the way the API sends it. */
export function problem(status: number, code: string) {
  return { type: "about:blank", title: "Server wording", status, code };
}
