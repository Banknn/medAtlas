import { afterEach, beforeEach, vi } from "vitest";
import { ApiError } from "./errors";
import { ProblemError } from "./problem";
import { uploadForm } from "./upload";

// MSW does not intercept jsdom's XMLHttpRequest in this setup, so the transport is tested with a
// hand-driven stand-in instead. Real-browser behaviour is checked by hand (see the M2 report).
class FakeRequest {
  static last: FakeRequest;
  method = "";
  url = "";
  headers: Record<string, string> = {};
  body: unknown;
  upload: { onprogress: ((event: ProgressEventInit) => void) | null } = { onprogress: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;
  status = 0;
  responseText = "";
  aborted = false;

  constructor() {
    FakeRequest.last = this;
  }
  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }
  setRequestHeader(name: string, value: string) {
    this.headers[name] = value;
  }
  send(body: unknown) {
    this.body = body;
  }
  abort() {
    this.aborted = true;
    this.onabort?.();
  }
  respond(status: number, text: string) {
    this.status = status;
    this.responseText = text;
    this.onload?.();
  }
}

const URL = "http://api.test/api/v1/documents";

function form() {
  const data = new FormData();
  data.append("file", new File(["SYNTHETIC. Note."], "note.txt", { type: "text/plain" }));
  return data;
}

const problemBody = (status: number, code: string) =>
  JSON.stringify({ type: "about:blank", title: "x", status, code });

beforeEach(() => vi.stubGlobal("XMLHttpRequest", FakeRequest));
afterEach(() => vi.unstubAllGlobals());

describe("uploadForm", () => {
  it("POSTs the form as given and asks for JSON", () => {
    const data = form();
    void uploadForm(URL, data);
    const request = FakeRequest.last;
    expect(request.method).toBe("POST");
    expect(request.url).toBe(URL);
    expect(request.body).toBe(data);
    expect(request.headers.Accept).toContain("application/json");
  });

  it("resolves with the status and parsed body of a success", async () => {
    const promise = uploadForm<{ id: string }>(URL, form());
    FakeRequest.last.respond(201, '{"id":"d1"}');
    await expect(promise).resolves.toEqual({ status: 201, data: { id: "d1" } });
  });

  it("keeps the status, so a repeat upload (200) can be told from a new one (201)", async () => {
    const promise = uploadForm(URL, form());
    FakeRequest.last.respond(200, '{"id":"v1"}');
    await expect(promise).resolves.toMatchObject({ status: 200 });
  });

  it("rejects with the server's problem code when the server refuses the upload", async () => {
    const promise = uploadForm(URL, form());
    FakeRequest.last.respond(415, problemBody(415, "unsupported_media_type"));
    const error = await promise.catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ProblemError);
    expect(error).toMatchObject({ status: 415, code: "unsupported_media_type" });
  });

  it("treats a non-JSON failure such as a proxy error page as an API error", async () => {
    const promise = uploadForm(URL, form());
    FakeRequest.last.respond(502, "<html>Bad Gateway</html>");
    const error = await promise.catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 502 });
  });

  it("does not accept a success that has no usable body", async () => {
    const promise = uploadForm(URL, form());
    FakeRequest.last.respond(200, "");
    await expect(promise).rejects.toBeInstanceOf(ApiError);
  });

  it("reports an unreachable server as status 0", async () => {
    const promise = uploadForm(URL, form());
    FakeRequest.last.onerror?.();
    await expect(promise).rejects.toMatchObject({ name: "ApiError", status: 0 });
  });

  it("reports upload progress as a fraction of the bytes sent", async () => {
    const fractions: number[] = [];
    const promise = uploadForm(URL, form(), { onProgress: (f) => fractions.push(f) });
    const request = FakeRequest.last;
    request.upload.onprogress?.({ lengthComputable: true, loaded: 25, total: 100 });
    request.upload.onprogress?.({ lengthComputable: true, loaded: 100, total: 100 });
    request.upload.onprogress?.({ lengthComputable: false, loaded: 5, total: 0 }); // ignored
    request.respond(201, "{}");
    await promise;
    expect(fractions).toEqual([0.25, 1]);
  });

  it("can be cancelled with an abort signal", async () => {
    const controller = new AbortController();
    const promise = uploadForm(URL, form(), { signal: controller.signal });
    controller.abort();
    await expect(promise).rejects.toMatchObject({ name: "AbortError" });
    expect(FakeRequest.last.aborted).toBe(true);
  });
});
