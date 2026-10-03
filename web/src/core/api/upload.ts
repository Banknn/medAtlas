import { ApiError } from "./errors";
import { errorFor } from "./problem";

export interface UploadOptions {
  /** Called with a fraction between 0 and 1 as the request body is sent. */
  onProgress?: (fraction: number) => void;
  signal?: AbortSignal;
}

function parseJson(text: string): unknown {
  try {
    return text ? JSON.parse(text) : undefined;
  } catch {
    return undefined; // not JSON, such as a proxy error page
  }
}

export interface UploadResult<T> {
  /** The HTTP status of the success, such as 201 (created) or 200 (already existed). */
  status: number;
  data: T;
}

/**
 * POST a multipart form and report upload progress. `fetch` cannot report upload progress, so this
 * is the one place the app uses XMLHttpRequest. It resolves with the status and parsed JSON body of
 * a success and rejects with a `ProblemError` or `ApiError` otherwise (status 0 means the server
 * could not be reached).
 */
export function uploadForm<T>(
  url: string,
  form: FormData,
  options: UploadOptions = {},
): Promise<UploadResult<T>> {
  return new Promise<UploadResult<T>>((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", url);
    request.setRequestHeader("Accept", "application/json, application/problem+json");
    request.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0)
        options.onProgress?.(event.loaded / event.total);
    };
    request.onload = () => {
      const body = parseJson(request.responseText);
      if (request.status >= 200 && request.status < 300 && body !== undefined) {
        resolve({ status: request.status, data: body as T });
      } else {
        reject(errorFor(request.status, body));
      }
    };
    request.onerror = () => reject(new ApiError(0));
    request.onabort = () => reject(new DOMException("The upload was cancelled", "AbortError"));
    options.signal?.addEventListener("abort", () => request.abort(), { once: true });
    request.send(form);
  });
}
