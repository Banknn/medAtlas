import { ApiError } from "./errors";
import type { components } from "./schema";

/** The API's one error shape (RFC 9457 problem details) with a stable machine-readable `code`. */
export type Problem = components["schemas"]["Problem"];

/** The server understood the request and refused it, saying why. */
export class ProblemError extends Error {
  readonly status: number;
  readonly code: string;
  readonly problem: Problem;

  constructor(problem: Problem) {
    super(problem.code);
    this.name = "ProblemError";
    this.status = problem.status;
    this.code = problem.code;
    this.problem = problem;
  }
}

export function isProblem(value: unknown): value is Problem {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as { code?: unknown; status?: unknown };
  return typeof candidate.code === "string" && typeof candidate.status === "number";
}

/** The error to throw for a response that was not a success. */
export function errorFor(status: number, body: unknown): Error {
  return isProblem(body) ? new ProblemError(body) : new ApiError(status);
}

/**
 * The data of an openapi-fetch result, or a thrown error: a `ProblemError` when the server sent a
 * problem document, otherwise an `ApiError` (for example a proxy error page).
 */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.data !== undefined) return result.data;
  throw errorFor(result.response.status, result.error);
}
