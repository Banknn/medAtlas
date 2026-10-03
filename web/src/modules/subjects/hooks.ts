import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createSubject, getSubject, listSubjects } from "./api";

// Query keys start with the resource name, so invalidating ["subjects"] refreshes everything about
// subjects, including the pickers other modules build from the same API.

export function useSubjects() {
  return useInfiniteQuery({
    queryKey: ["subjects", "list"],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) => listSubjects(pageParam, signal),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export function useSubject(subjectId: string) {
  return useQuery({
    queryKey: ["subjects", subjectId],
    queryFn: ({ signal }) => getSubject(subjectId, signal),
  });
}

export function useCreateSubject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createSubject,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["subjects"] }),
  });
}
