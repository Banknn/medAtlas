import { useTranslation } from "react-i18next";
import { ApiError } from "./errors";
import { ProblemError } from "./problem";

/**
 * Translation keys for the problem codes the API can send. The server's own `title` is English and
 * is never shown: messages come from the translation files, so they follow the UI language.
 */
const problemKeys = {
  validation_error: "errors.problem.validation_error",
  file_too_large: "errors.problem.file_too_large",
  unsupported_media_type: "errors.problem.unsupported_media_type",
  empty_file: "errors.problem.empty_file",
  subject_not_found: "errors.problem.subject_not_found",
  document_not_found: "errors.problem.document_not_found",
  document_version_not_found: "errors.problem.document_version_not_found",
  parse_not_found: "errors.problem.parse_not_found",
  document_already_assigned: "errors.problem.document_already_assigned",
  document_not_assigned: "errors.problem.document_not_assigned",
  reason_required: "errors.problem.reason_required",
  subject_unchanged: "errors.problem.subject_unchanged",
  invalid_birth_date: "errors.problem.invalid_birth_date",
  invalid_document_date: "errors.problem.invalid_document_date",
  invalid_date_range: "errors.problem.invalid_date_range",
  stored_content_unavailable: "errors.problem.stored_content_unavailable",
  subject_required: "errors.problem.subject_required",
  parse_required: "errors.problem.parse_required",
  provider_not_configured: "errors.problem.provider_not_configured",
  document_has_derived_data: "errors.problem.document_has_derived_data",
  fact_not_found: "errors.problem.fact_not_found",
  decision_conflict: "errors.problem.decision_conflict",
  invalid_transition: "errors.problem.invalid_transition",
  decision_reason_required: "errors.problem.decision_reason_required",
  correction_required: "errors.problem.correction_required",
  correction_not_allowed: "errors.problem.correction_not_allowed",
  correction_unchanged: "errors.problem.correction_unchanged",
  correction_type_mismatch: "errors.problem.correction_type_mismatch",
  invalid_reason: "errors.problem.invalid_reason",
  terminology_not_loaded: "errors.problem.terminology_not_loaded",
  facts_required: "errors.problem.facts_required",
  mapping_not_found: "errors.problem.mapping_not_found",
  schema_out_of_date: "errors.problem.schema_out_of_date",
  evaluation_subject: "errors.problem.evaluation_subject",
  evaluation_document_immutable: "errors.problem.evaluation_document_immutable",
  generation_failed: "errors.problem.generation_failed",
  dataset_changed: "errors.problem.dataset_changed",
  batch_not_found: "errors.problem.batch_not_found",
  invalid_query: "errors.problem.invalid_query",
  document_has_chunks: "errors.problem.document_has_chunks",
  chunk_required: "errors.problem.chunk_required",
  document_has_embeddings: "errors.problem.document_has_embeddings",
  // Semantic search (ADR-0025 P-13b, P-13e, P-13f). The Thai of every string added for semantic
  // search, these three and the ones under `search.mode`, `search.semantic`, and `search.embed`, is
  // unreviewed (D11).
  operators_not_supported: "errors.problem.operators_not_supported",
  phrase_not_embeddable: "errors.problem.phrase_not_embeddable",
  embedder_unavailable: "errors.problem.embedder_unavailable",
} as const;

function isKnownCode(code: string): code is keyof typeof problemKeys {
  return code in problemKeys;
}

/** A function that turns any error from an API call into a message for the person. */
export function useErrorMessage(): (error: unknown) => string {
  const { t } = useTranslation();
  return (error) => {
    if (error instanceof ProblemError && isKnownCode(error.code)) return t(problemKeys[error.code]);
    if (error instanceof ApiError && error.status === 0) return t("errors.unreachable");
    return t("errors.generic");
  };
}
