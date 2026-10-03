import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createAssignment,
  type DocumentFilters,
  getDocument,
  listAssignments,
  listDocuments,
  listSubjectOptions,
  listVersions,
  type NewAssignment,
  type NewDocument,
  uploadDocument,
  uploadVersion,
} from "./api";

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
    mutationFn: ({ file, onProgress }: { file: File } & ProgressVariables) =>
      uploadVersion(documentId, file, { onProgress }),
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
