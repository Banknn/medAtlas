import { api } from "@/core/api/client";
import { unwrap } from "@/core/api/problem";
import type { components } from "@/core/api/schema";

type Schemas = components["schemas"];

export type FactProvenance = Schemas["FactProvenanceResponse"];
export type ProvenanceRun = FactProvenance["runs"][number];
export type ProvenanceCall = ProvenanceRun["calls"][number];
export type IntegrityReport = Schemas["IntegrityReportResponse"];
export type IntegrityCheck = IntegrityReport["checks"][number];
export type IntegrityViolation = IntegrityCheck["listed"][number];
export type CheckGroup = IntegrityCheck["group"];

/** How many violations of each check the report lists (the counts are always complete). */
export const VIOLATIONS_LISTED = 20;

/**
 * A fact's whole history: its document, what supports it, the extractions that found it with the
 * recorded model calls they made, and what people decided. A record only: it carries no model input
 * or output, and it does not say which call produced the fact, because that is not recorded.
 */
export async function getFactProvenance(factId: string, signal?: AbortSignal) {
  return unwrap(
    await api.GET("/api/v1/facts/{fact_id}/provenance", {
      params: { path: { fact_id: factId } },
      signal,
    }),
  );
}

/**
 * The data-health report: every integrity check over the records, in one snapshot. A check that could
 * not run says so; it is never reported as passed. Refused with `schema_out_of_date` (503) when a
 * migration is not applied.
 */
export async function getIntegrityReport(signal?: AbortSignal) {
  return unwrap(
    await api.GET("/api/v1/integrity", {
      params: { query: { limit: VIOLATIONS_LISTED } },
      signal,
    }),
  );
}
