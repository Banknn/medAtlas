import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { expectNoAxeViolations } from "@/core/test/a11y";
import {
  apiPath,
  document,
  failedRun,
  page,
  problem,
  processingRun,
  queuedRun,
} from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { VersionSearch } from "./VersionSearch";

// Polling is fast in tests, so a change in the fake server shows up within a few milliseconds.
vi.mock("./polling", () => ({ PREPARE_POLL_INTERVAL_MS: 20 }));

const RUNS = apiPath("/api/v1/processing-runs");
const CHUNK = apiPath("/api/v1/documents/d-1/versions/v-1/chunk");
const DOCUMENT = apiPath("/api/v1/documents/d-1");

type Run = ReturnType<typeof processingRun>;

const chunkRun = (overrides: Partial<Run> = {}) =>
  processingRun({
    id: "c-1",
    stage: "chunk",
    component_name: "chunk_text",
    parent_run_id: "r-1",
    ...overrides,
  });

/** A fake of the endpoints the panel talks to. */
function serve(initial: { runs?: Run[]; subjectId?: string | null; parsed?: boolean } = {}) {
  const state = {
    runs: initial.runs ?? [],
    starts: 0,
    runRequests: [] as URLSearchParams[],
  };
  server.use(
    http.get(RUNS, ({ request }) => {
      state.runRequests.push(new URL(request.url).searchParams);
      return HttpResponse.json(page(state.runs));
    }),
    http.get(DOCUMENT, () =>
      HttpResponse.json(
        document({ subject_id: initial.subjectId === undefined ? "s-1" : initial.subjectId }),
      ),
    ),
    http.post(CHUNK, () => {
      state.starts += 1;
      const run = queuedRun({ id: "c-new", stage: "chunk", component_name: "chunk_text" });
      state.runs = [run];
      return HttpResponse.json(run, { status: 202 });
    }),
  );
  return state;
}

function renderPanel(parsed = true) {
  return renderWithProviders(<VersionSearch documentId="d-1" versionId="v-1" parsed={parsed} />);
}

describe("VersionSearch", () => {
  it("offers to prepare a version that has not been prepared, and queues it for the worker", async () => {
    const fake = serve();
    const { container } = renderPanel();
    expect(await screen.findByText("Not prepared for search yet")).toBeInTheDocument();
    expect(fake.runRequests[0]?.get("stage")).toBe("chunk");
    expect(fake.runRequests[0]?.get("document_version_id")).toBe("v-1");
    expect(
      screen.getByText(
        "Once a version is prepared, this document’s subject can no longer be changed.",
      ),
    ).toBeInTheDocument();
    await expectNoAxeViolations(container);

    await userEvent.click(screen.getByRole("button", { name: "Prepare for search" }));
    expect(await screen.findByText("Waiting for the worker")).toBeInTheDocument();
    expect(fake.starts).toBe(1);
    // Nothing to do but wait: no second action while a run is unfinished.
    expect(screen.queryByRole("button", { name: /Prepare/ })).not.toBeInTheDocument();
  });

  it("follows the run to the end, then links to the search of the subject", async () => {
    const fake = serve({ runs: [queuedRun({ id: "c-1", stage: "chunk" })] });
    renderPanel();
    expect(await screen.findByText("Waiting for the worker")).toBeInTheDocument();
    fake.runs = [chunkRun()];
    expect(await screen.findByText("Prepared for search")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Search this subject" })).toHaveAttribute(
      "href",
      "/subjects/s-1/search",
    );
    expect(screen.getByRole("button", { name: "Prepare again" })).toBeEnabled();
  });

  it("says in the app's words why a preparation failed, and offers to try again", async () => {
    serve({ runs: [failedRun({ id: "c-1", stage: "chunk", error_code: "worker_lost" })] });
    renderPanel();
    expect(await screen.findByText("Preparing failed")).toBeInTheDocument();
    expect(
      screen.getByText(
        "The worker stopped before it finished. Make sure the worker is running, then try again.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try preparing again" })).toBeEnabled();
  });

  it("asks for a parse first when there is none, and does not offer to start", async () => {
    const fake = serve();
    renderPanel(false);
    expect(
      await screen.findByText("Parse this version first. Search reads the parsed text."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Prepare for search" })).toBeDisabled();
    expect(fake.starts).toBe(0);
  });

  it("asks for a subject first when the document has none, with a way to assign one", async () => {
    serve({ subjectId: null });
    renderPanel();
    expect(
      await screen.findByText(
        /Assign this document to a subject first\. A search is always inside one subject\./,
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Go to the document to assign a subject" }),
    ).toHaveAttribute("href", "/documents/d-1");
    expect(screen.getByRole("button", { name: "Prepare for search" })).toBeDisabled();
  });

  it("explains it, and changes nothing, when the version is already prepared", async () => {
    serve({ runs: [] });
    server.use(http.post(CHUNK, () => HttpResponse.json(chunkRun(), { status: 200 })));
    renderPanel();
    await userEvent.click(await screen.findByRole("button", { name: "Prepare for search" }));
    expect(
      await screen.findByText("This version is already prepared for search. Nothing changed."),
    ).toBeInTheDocument();
  });

  it("shows the app's own wording when preparing cannot be started", async () => {
    serve();
    server.use(
      http.post(CHUNK, () => HttpResponse.json(problem(409, "subject_required"), { status: 409 })),
    );
    renderPanel();
    await userEvent.click(await screen.findByRole("button", { name: "Prepare for search" }));
    const alert = await screen.findByRole("alert");
    expect(alert).not.toHaveTextContent("Server wording");
    expect(screen.getByRole("button", { name: "Prepare for search" })).toBeEnabled();
  });

  it("shows an error with a way to retry when the preparations cannot be loaded", async () => {
    server.use(
      http.get(RUNS, () => HttpResponse.json(problem(500, "internal_error"), { status: 500 })),
    );
    renderPanel();
    expect(
      await screen.findByText("The preparations could not be loaded. Try again."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
