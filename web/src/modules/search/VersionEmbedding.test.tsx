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
import { VersionEmbedding } from "./VersionEmbedding";

// Polling is fast in tests, so a change in the fake server shows up within a few milliseconds.
vi.mock("./polling", () => ({ PREPARE_POLL_INTERVAL_MS: 20 }));

const RUNS = apiPath("/api/v1/processing-runs");
const EMBED = apiPath("/api/v1/documents/d-1/versions/v-1/embed");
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

const embedRun = (overrides: Partial<Run> = {}) =>
  processingRun({
    id: "e-1",
    stage: "embed",
    component_name: "embed_chunks",
    parent_run_id: "c-1",
    provider: "fake-embedding",
    model: "fake-char-pattern@1",
    ...overrides,
  });

/** A fake of the endpoints the panel talks to: runs of either stage, told apart by the request. */
function serve(initial: { chunks?: Run[]; embeds?: Run[]; subjectId?: string | null } = {}) {
  const state = {
    chunks: initial.chunks ?? [chunkRun()],
    embeds: initial.embeds ?? [],
    starts: 0,
    stages: [] as (string | null)[],
  };
  server.use(
    http.get(RUNS, ({ request }) => {
      const stage = new URL(request.url).searchParams.get("stage");
      state.stages.push(stage);
      return HttpResponse.json(page(stage === "embed" ? state.embeds : state.chunks));
    }),
    http.get(DOCUMENT, () =>
      HttpResponse.json(
        document({ subject_id: initial.subjectId === undefined ? "s-1" : initial.subjectId }),
      ),
    ),
    http.post(EMBED, () => {
      state.starts += 1;
      const run = queuedRun({ id: "e-new", stage: "embed", component_name: "embed_chunks" });
      state.embeds = [run];
      return HttpResponse.json(run, { status: 202 });
    }),
  );
  return state;
}

function renderPanel() {
  return renderWithProviders(<VersionEmbedding documentId="d-1" versionId="v-1" />);
}

describe("VersionEmbedding", () => {
  it("offers to embed a prepared version, says what the embedder is, and queues it", async () => {
    const fake = serve();
    const { container } = renderPanel();
    expect(await screen.findByText("Not embedded yet")).toBeInTheDocument();
    expect(fake.stages).toContain("embed");
    expect(fake.stages).toContain("chunk");
    expect(screen.getByText(/fake, test-only embedder/)).toBeInTheDocument();
    expect(
      screen.getByText(/does not understand words, languages, or medicine/),
    ).toBeInTheDocument();
    await expectNoAxeViolations(container);

    await userEvent.click(screen.getByRole("button", { name: "Embed for search by meaning" }));
    expect(await screen.findByText("Waiting for the worker")).toBeInTheDocument();
    expect(fake.starts).toBe(1);
    expect(screen.queryByRole("button", { name: /Embed/ })).not.toBeInTheDocument();
  });

  it("follows the run to the end, names the model, and links to the search by meaning", async () => {
    const fake = serve({ embeds: [queuedRun({ id: "e-1", stage: "embed" })] });
    renderPanel();
    expect(await screen.findByText("Waiting for the worker")).toBeInTheDocument();
    fake.embeds = [embedRun()];
    expect(await screen.findByText("Embedded")).toBeInTheDocument();
    expect(screen.getByText("Embedder: fake-char-pattern@1 (fake-embedding)")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Search this subject" })).toHaveAttribute(
      "href",
      "/subjects/s-1/search?mode=semantic",
    );
    expect(screen.getByRole("button", { name: "Embed again" })).toBeEnabled();
  });

  it("says when the embedding was made from an earlier preparation, and offers to embed again", async () => {
    serve({
      chunks: [chunkRun({ id: "c-2" }), chunkRun({ id: "c-1" })],
      embeds: [embedRun({ parent_run_id: "c-1" })],
    });
    renderPanel();
    expect(await screen.findByText("Embedded")).toBeInTheDocument();
    expect(
      screen.getByText(/made from an earlier preparation of this version for search/),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Embed again" })).toBeEnabled();
    // The search of this subject would not read these vectors, so the link is not offered.
    expect(screen.queryByRole("link", { name: "Search this subject" })).not.toBeInTheDocument();
  });

  it("asks for a preparation first when there is none, and does not offer to start", async () => {
    const fake = serve({ chunks: [] });
    renderPanel();
    expect(
      await screen.findByText(
        "Prepare this version for search first. Embedding reads its passages.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Embed for search by meaning" })).toBeDisabled();
    expect(fake.starts).toBe(0);
  });

  it("asks for a subject first when the document has none, with a way to assign one", async () => {
    serve({ subjectId: null });
    renderPanel();
    expect(await screen.findByText(/Assign this document to a subject first/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Embed for search by meaning" })).toBeDisabled();
  });

  it("says in the app's words why an embedding failed, and offers to try again", async () => {
    serve({
      embeds: [failedRun({ id: "e-1", stage: "embed", error_code: "model_output_invalid" })],
    });
    renderPanel();
    expect(await screen.findByText("Embedding failed")).toBeInTheDocument();
    expect(
      screen.getByText(
        "The embedder gave an answer that failed the checks, so nothing was stored. Try again later.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try embedding again" })).toBeEnabled();
  });

  it("explains it, and changes nothing, when the version is already embedded", async () => {
    serve();
    server.use(http.post(EMBED, () => HttpResponse.json(embedRun(), { status: 200 })));
    renderPanel();
    await userEvent.click(
      await screen.findByRole("button", { name: "Embed for search by meaning" }),
    );
    expect(
      await screen.findByText("This version is already embedded. Nothing changed."),
    ).toBeInTheDocument();
  });

  it("shows the app's own wording when embedding cannot be started", async () => {
    serve();
    server.use(
      http.post(EMBED, () => HttpResponse.json(problem(409, "chunk_required"), { status: 409 })),
    );
    renderPanel();
    await userEvent.click(
      await screen.findByRole("button", { name: "Embed for search by meaning" }),
    );
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Prepare this version for search first");
    expect(alert).not.toHaveTextContent("Server wording");
  });

  it("shows an error with a way to retry when the embeddings cannot be loaded", async () => {
    server.use(
      http.get(RUNS, () => HttpResponse.json(problem(500, "internal_error"), { status: 500 })),
    );
    renderPanel();
    expect(
      await screen.findByText("The embeddings could not be loaded. Try again."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
