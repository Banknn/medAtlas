/** The server answered, but not with a body we can use (for example a proxy error page). */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number) {
    super(`Unexpected API response (HTTP ${status})`);
    this.name = "ApiError";
    this.status = status;
  }
}
