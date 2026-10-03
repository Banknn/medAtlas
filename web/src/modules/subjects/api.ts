import { api } from "@/core/api/client";
import { unwrap } from "@/core/api/problem";
import type { components } from "@/core/api/schema";

export type Subject = components["schemas"]["SubjectResponse"];
export type NewSubject = components["schemas"]["CreateSubjectRequest"];

export async function listSubjects(cursor: string | undefined, signal?: AbortSignal) {
  return unwrap(await api.GET("/api/v1/subjects", { params: { query: { cursor } }, signal }));
}

export async function getSubject(subjectId: string, signal?: AbortSignal) {
  return unwrap(
    await api.GET("/api/v1/subjects/{subject_id}", {
      params: { path: { subject_id: subjectId } },
      signal,
    }),
  );
}

export async function createSubject(subject: NewSubject) {
  return unwrap(await api.POST("/api/v1/subjects", { body: subject }));
}
