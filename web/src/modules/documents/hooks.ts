import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createAssignment,
  type DocumentFilters,
  getDocument,
  getSubjectPurpose,
  getVersion,
  listAssignments,
  listDocuments,
  listParseRuns,
  listSegments,
  listSubjectOptions,
  listVersions,
  type NewAssignment,
  type NewDocument,
  type RecordedDate,
  startParse,
  uploadDocument,
  uploadVersion,
} from "./api";
import { parseState } from "./parseState";
import { PARSE_POLL_INTERVAL_MS } from "./polling";

// Query keys start with the resource name, so invalidating ["documents"] refreshes every list and
// detail view of documents at once.

export function useDocuments(filters: DocumentFilters) {
  return useInfiniteQuery({
    queryKey: ["documents", "list", filters],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) => listDocuments(filters, pageParam, signal),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export function useDocument(documentId: string) {
  return useQuery({
    queryKey: ["documents", documentId],
    queryFn: ({ signal }) => getDocument(documentId, signal),
  });
}

export function useVersions(documentId: string) {
  return useQuery({
    queryKey: ["documents", documentId, "versions"],
    queryFn: ({ signal }) => listVersions(documentId, signal),
  });
}

export function useAssignments(documentId: string) {
  return useQuery({
    queryKey: ["documents", documentId, "assignments"],
    queryFn: ({ signal }) => listAssignments(documentId, signal),
  });
}

/** The purpose of the subject a document belongs to (none for an unassigned document). */
export function useSubjectPurpose(subjectId: string | null | undefined) {
  return useQuery({
    queryKey: ["subjects", subjectId, "purpose"],
    queryFn: ({ signal }) => getSubjectPurpose(subjectId ?? "", signal),
    enabled: Boolean(subjectId),
  });
}

/** The subjects a document can be assigned to, for a picker. Shares the "subjects" key prefix. */
export function useSubjectOptions({ enabled = true }: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: ["subjects", "options"],
    queryFn: ({ signal }) => listSubjectOptions(signal),
    enabled,
  });
}

interface ProgressVariables {
  onProgress: (fraction: number) => void;
}

export function useUploadDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ onProgress, ...document }: NewDocument & ProgressVariables) =>
      uploadDocument(document, { onProgress }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["documents"] }),
  });
}

export function useUploadVersion(documentId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      file,
      documentDate,
      onProgress,
    }: { file: File; documentDate?: RecordedDate } & ProgressVariables) =>
      uploadVersion(documentId, file, { onProgress }, documentDate),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["documents"] }),
  });
}

export function useCreateAssignment(documentId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (assignment: NewAssignment) => createAssignment(documentId, assignment),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["documents"] }),
  });
}

export function useVersion(documentId: string, versionId: string) {
  return useQuery({
    queryKey: ["documents", documentId, "versions", versionId],
    queryFn: ({ signal }) => getVersion(documentId, versionId, signal),
  });
}

const parseRunsKey = (documentId: string, versionId: string) =>
  ["documents", documentId, "versions", versionId, "parse-runs"] as const;

/** A version's parses, asked for again every few seconds for as long as one is unfinished. */
export function useParseRuns(documentId: string, versionId: string) {
  return useQuery({
    queryKey: parseRunsKey(documentId, versionId),
    queryFn: ({ signal }) => listParseRuns(versionId, signal),
    refetchInterval: (query) =>
      query.state.data && parseState(query.state.data).active ? PARSE_POLL_INTERVAL_MS : false,
  });
}

/**
 * The segments of one parse (the latest successful one when `parseRunId` is undefined). The key holds
 * the latest success too, so when a new parse finishes the text is fetched again.
 */
export function useSegments(
  documentId: string,
  versionId: string,
  parseRunId: string | undefined,
  latestSucceededId: string | undefined,
  { enabled }: { enabled: boolean },
) {
  return useInfiniteQuery({
    queryKey: [
      "documents",
      documentId,
      "versions",
      versionId,
      "segments",
      parseRunId ?? "current",
      latestSucceededId ?? null,
    ],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) =>
      listSegments(documentId, versionId, parseRunId, pageParam, signal),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    enabled,
  });
}

export function useStartParse(documentId: string, versionId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => startParse(documentId, versionId),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: parseRunsKey(documentId, versionId) }),
  });
}
