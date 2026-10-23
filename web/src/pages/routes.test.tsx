import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { createMemoryRouter, RouterProvider } from "react-router";
import { setLanguage } from "@/core/i18n";
import { createQueryClient } from "@/core/query/queryClient";
import {
  apiPath,
  document,
  integrityReport,
  page,
  provenance,
  subject,
  syntheticBatch,
  version,
} from "@/core/test/fixtures";
import { API_ORIGIN, server } from "@/core/test/server";
import { routes } from "./routes";

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  return render(
    <QueryClientProvider client={createQueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

describe("routes", () => {
  it("renders the system status page at /", async () => {
    server.use(
      http.get(`${API_ORIGIN}/api/v1/health`, () =>
        HttpResponse.json({
          status: "ok",
          version: "0.1.0",
          checked_at: "2026-10-01T04:29:06Z",
          checks: [],
        }),
      ),
    );
    renderAt("/");
    expect(screen.getByRole("heading", { level: 1, name: "System status" })).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: "The service is available" }),
    ).toBeInTheDocument();
  });

  it("renders the documents page with its list, filter, and upload form at /documents", async () => {
    server.use(
      http.get(apiPath("/api/v1/documents"), () => HttpResponse.json(page([document()]))),
      http.get(apiPath("/api/v1/subjects"), () => HttpResponse.json(page([subject()]))),
    );
    renderAt("/documents");
    expect(screen.getByRole("heading", { level: 1, name: "Documents" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "discharge-summary.txt" })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Show" })).toBeInTheDocument();

    // The upload form waits behind the page's main action, so it does not push the list down.
    expect(screen.queryByRole("heading", { name: "Upload a document" })).not.toBeInTheDocument();
    const action = screen.getByRole("button", { name: "Upload document" });
    expect(action).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(action);
    expect(action).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("heading", { name: "Upload a document" })).toBeInTheDocument();
  });

  it("filters the documents page by the state in the URL", async () => {
    const requested: (string | null)[] = [];
    server.use(
      http.get(apiPath("/api/v1/documents"), ({ request }) => {
        requested.push(new URL(request.url).searchParams.get("subject_state"));
        return HttpResponse.json(page([]));
      }),
      http.get(apiPath("/api/v1/subjects"), () => HttpResponse.json(page([]))),
    );
    renderAt("/documents?state=unassigned");
    expect(
      await screen.findByRole("heading", { name: "No unassigned documents" }),
    ).toBeInTheDocument();
    expect(requested).toEqual(["unassigned"]);
    expect(screen.getByRole("link", { name: "Unassigned" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("ignores a state in the URL that it does not know", async () => {
    const requested: (string | null)[] = [];
    server.use(
      http.get(apiPath("/api/v1/documents"), ({ request }) => {
        requested.push(new URL(request.url).searchParams.get("subject_state"));
        return HttpResponse.json(page([]));
      }),
      http.get(apiPath("/api/v1/subjects"), () => HttpResponse.json(page([]))),
    );
    renderAt("/documents?state=proposed");
    await screen.findByRole("heading", { name: "No documents yet" });
    expect(requested).toEqual([null]);
  });

  it("renders the version viewer at /documents/:id/versions/:id, from a link on the document", async () => {
    const base = apiPath("/api/v1/documents/d-1");
    server.use(
      http.get(base, () => HttpResponse.json(document())),
      http.get(`${base}/versions`, () => HttpResponse.json(page([version()]))),
      http.get(`${base}/assignments`, () => HttpResponse.json(page([]))),
      http.get(apiPath("/api/v1/subjects"), () => HttpResponse.json(page([]))),
      http.get(`${base}/versions/v-1`, () => HttpResponse.json(version())),
      http.get(apiPath("/api/v1/processing-runs"), () => HttpResponse.json(page([]))),
    );
    renderAt("/documents/d-1");
    await userEvent.click(
      await screen.findByRole("link", { name: "Read discharge-summary.txt, version 1" }),
    );

    expect(
      await screen.findByRole("heading", { level: 1, name: "discharge-summary.txt" }),
    ).toBeInTheDocument();
    expect(await screen.findByText("Not parsed yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to document" })).toHaveAttribute(
      "href",
      "/documents/d-1",
    );
    // The document list in the menu stays the current section while one of its versions is read.
    expect(screen.getByRole("link", { name: "Documents" })).toHaveAttribute("aria-current", "page");
  });

  it("renders the review page at /review, with the queue beside the fact and the safety words", async () => {
    server.use(http.get(apiPath("/api/v1/review/facts"), () => HttpResponse.json(page([]))));
    renderAt("/review");
    expect(screen.getByRole("heading", { level: 1, name: "Review facts" })).toBeInTheDocument();
    expect(
      screen.getByText(/It does not mean the statement is true, and nothing here is advice/),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: "Nothing left to review" }),
    ).toBeInTheDocument();
    // The menu marks Review as the current section.
    expect(screen.getByRole("link", { name: "Review" })).toHaveAttribute("aria-current", "page");
  });

  it("renders the terminology page at /terminology, with what is loaded and a way to look concepts up", async () => {
    server.use(
      http.get(apiPath("/api/v1/terminology/systems"), () => HttpResponse.json({ items: [] })),
      http.get(apiPath("/api/v1/terminology/concepts"), () => HttpResponse.json(page([]))),
    );
    renderAt("/terminology");
    expect(screen.getByRole("heading", { level: 1, name: "Terminology" })).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: "No terminology is loaded" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Look up a concept" })).toBeInTheDocument();
    // The menu marks Terminology as the current section, and the page links to its other page.
    expect(screen.getAllByRole("link", { name: "Terminology" })[0]).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("link", { name: "Mapping review" })).toHaveAttribute(
      "href",
      "/terminology/review",
    );
  });

  it("renders the mapping review page at /terminology/review, with the safety words", async () => {
    server.use(http.get(apiPath("/api/v1/review/mappings"), () => HttpResponse.json(page([]))));
    renderAt("/terminology/review");
    expect(screen.getByRole("heading", { level: 1, name: "Mapping review" })).toBeInTheDocument();
    expect(screen.getByText(/Nothing is verified for you/)).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: "Nothing left to review" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Concepts" })).toHaveAttribute("href", "/terminology");
    // The menu keeps Terminology as the current section on its second page.
    expect(screen.getAllByRole("link", { name: "Terminology" })[0]).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("renders the subjects page with its list and creation form at /subjects", async () => {
    server.use(http.get(apiPath("/api/v1/subjects"), () => HttpResponse.json(page([subject()]))));
    renderAt("/subjects");
    expect(screen.getByRole("heading", { level: 1, name: "Subjects" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "SYN-0001" })).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Create a synthetic subject" }),
    ).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "New subject" }));
    expect(screen.getByRole("heading", { name: "Create a synthetic subject" })).toBeInTheDocument();
  });

  it("shows a subject, its documents, and an upload form that is fixed to that subject", async () => {
    server.use(
      http.get(apiPath("/api/v1/subjects/s-1"), () => HttpResponse.json(subject())),
      http.get(apiPath("/api/v1/documents"), () => HttpResponse.json(page([document()]))),
    );
    renderAt("/subjects/s-1");
    expect(await screen.findByRole("heading", { level: 1, name: "SYN-0001" })).toBeInTheDocument();
    const documents = await screen.findByRole("region", { name: "Documents" });
    expect(
      await within(documents).findByRole("link", { name: "discharge-summary.txt" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "All subjects" })).toHaveAttribute("href", "/subjects");
    await userEvent.click(screen.getByRole("button", { name: "Upload document" }));
    expect(screen.getByRole("heading", { name: "Upload a document" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Subject (optional)")).not.toBeInTheDocument();
  });

  it("offers a search of a subject from its page, to evaluation subjects too", async () => {
    server.use(
      http.get(apiPath("/api/v1/subjects/s-5"), () =>
        HttpResponse.json(
          subject({ id: "s-5", display_label: "GEN-1-0001", purpose: "evaluation" }),
        ),
      ),
      http.get(apiPath("/api/v1/documents"), () => HttpResponse.json(page([]))),
    );
    renderAt("/subjects/s-5");
    expect(await screen.findByRole("link", { name: "Search" })).toHaveAttribute(
      "href",
      "/subjects/s-5/search",
    );
  });

  it("renders the search of one subject at /subjects/:id/search, with no search of its own in the menu", async () => {
    server.use(http.get(apiPath("/api/v1/subjects/s-1"), () => HttpResponse.json(subject())));
    renderAt("/subjects/s-1/search");
    expect(await screen.findByRole("heading", { level: 1, name: "Search" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Back to SYN-0001" })).toHaveAttribute(
      "href",
      "/subjects/s-1",
    );
    expect(screen.getByLabelText("Words to look for")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Search this subject" })).toBeInTheDocument();
    // A search is always inside one subject, so there is no menu item that searches everything.
    for (const navigation of screen.getAllByRole("navigation")) {
      expect(within(navigation).queryByRole("link", { name: /Search/ })).not.toBeInTheDocument();
    }
  });

  it("says the subject does not exist, with no search form, at the search of a subject that does not", async () => {
    server.use(
      http.get(apiPath("/api/v1/subjects/s-9"), () =>
        HttpResponse.json(
          { type: "about:blank", title: "x", status: 404, code: "subject_not_found" },
          { status: 404 },
        ),
      ),
    );
    renderAt("/subjects/s-9/search");
    expect(await screen.findByRole("heading", { name: "Subject not found" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Words to look for")).not.toBeInTheDocument();
  });

  it("renders the synthetic data page with its batches and a generator behind its action", async () => {
    server.use(
      http.get(apiPath("/api/v1/synthetic/batches"), () =>
        HttpResponse.json(page([syntheticBatch({ label: "generated-seed1" })])),
      ),
    );
    renderAt("/synthetic");
    expect(screen.getByRole("heading", { level: 1, name: "Synthetic data" })).toBeInTheDocument();
    // The synthetic-only marker and the research-use notice are on this page like every other.
    expect(screen.getAllByText("Synthetic data only")).not.toHaveLength(0);
    expect(screen.getByRole("contentinfo")).toHaveTextContent("uses synthetic data only");
    expect(await screen.findByText("generated-seed1")).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", {
        name: "Generate a batch of synthetic subjects and documents",
      }),
    ).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Generate a batch" }));
    expect(
      screen.getByRole("heading", { name: "Generate a batch of synthetic subjects and documents" }),
    ).toBeInTheDocument();
  });

  it("lists the subjects of one batch, says so, and offers all subjects again", async () => {
    const asked: (string | null)[] = [];
    server.use(
      http.get(apiPath("/api/v1/subjects"), ({ request }) => {
        asked.push(new URL(request.url).searchParams.get("synthetic_batch_id"));
        return HttpResponse.json(
          page([subject({ display_label: "GEN-1-0001", purpose: "evaluation" })]),
        );
      }),
      http.get(apiPath("/api/v1/synthetic/batches/b-1"), () =>
        HttpResponse.json(syntheticBatch({ id: "b-1", label: "generated-seed1" })),
      ),
    );
    renderAt("/subjects?batch=b-1");
    expect(await screen.findByRole("link", { name: "GEN-1-0001" })).toBeInTheDocument();
    expect(
      await screen.findByText(/Showing the subjects of batch generated-seed1/),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Show all subjects" })).toHaveAttribute(
      "href",
      "/subjects",
    );
    expect(asked).toContain("b-1");
  });

  it("offers an evaluation subject no upload, and says why", async () => {
    server.use(
      http.get(apiPath("/api/v1/subjects/s-5"), () =>
        HttpResponse.json(
          subject({
            id: "s-5",
            display_label: "GEN-1-0001",
            purpose: "evaluation",
            synthetic_batch_id: "b-1",
          }),
        ),
      ),
      http.get(apiPath("/api/v1/documents"), () => HttpResponse.json(page([document()]))),
    );
    renderAt("/subjects/s-5");
    expect(
      await screen.findByRole("heading", { level: 1, name: "GEN-1-0001" }),
    ).toBeInTheDocument();
    expect(await screen.findByText(/belongs to an evaluation batch/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Upload document" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Upload a document" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Timeline" })).toBeInTheDocument();
  });

  it("offers no documents or upload for a subject that does not exist", async () => {
    server.use(
      http.get(apiPath("/api/v1/subjects/s-9"), () =>
        HttpResponse.json(
          { type: "about:blank", title: "x", status: 404, code: "subject_not_found" },
          { status: 404 },
        ),
      ),
    );
    renderAt("/subjects/s-9");
    expect(await screen.findByRole("heading", { name: "Subject not found" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Upload a document" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Upload document" })).not.toBeInTheDocument();
  });

  it("renders a document at /documents/:id", async () => {
    server.use(
      http.get(apiPath("/api/v1/documents/d-1"), () => HttpResponse.json(document())),
      http.get(apiPath("/api/v1/documents/d-1/versions"), () => HttpResponse.json(page([]))),
      http.get(apiPath("/api/v1/documents/d-1/assignments"), () => HttpResponse.json(page([]))),
      http.get(apiPath("/api/v1/subjects"), () => HttpResponse.json(page([]))),
    );
    renderAt("/documents/d-1");
    expect(
      await screen.findByRole("heading", { level: 1, name: "discharge-summary.txt" }),
    ).toBeInTheDocument();
  });

  it("renders the documents page in Thai when Thai is chosen", async () => {
    server.use(
      http.get(apiPath("/api/v1/documents"), () => HttpResponse.json(page([]))),
      http.get(apiPath("/api/v1/subjects"), () => HttpResponse.json(page([]))),
    );
    await setLanguage("th");
    renderAt("/documents");
    expect(screen.getByRole("heading", { level: 1, name: "เอกสาร" })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "ยังไม่มีเอกสาร" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "อัปโหลดเอกสาร" }));
    expect(screen.getByRole("heading", { name: "อัปโหลดเอกสาร" })).toBeInTheDocument();
    expect(screen.getByLabelText("ประเภทเอกสาร")).toBeInTheDocument();
    expect(screen.queryByText("No documents yet")).not.toBeInTheDocument();
  });

  it("renders the data-health report at /data-health", async () => {
    server.use(http.get(apiPath("/api/v1/integrity"), () => HttpResponse.json(integrityReport())));
    renderAt("/data-health");
    expect(screen.getByRole("heading", { level: 1, name: "Data health" })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "All checks passed" })).toBeInTheDocument();
  });

  it("renders where a fact came from at /facts/:id/provenance", async () => {
    server.use(
      http.get(apiPath("/api/v1/facts/f-1/provenance"), () => HttpResponse.json(provenance())),
    );
    renderAt("/facts/f-1/provenance");
    expect(
      screen.getByRole("heading", { level: 1, name: "Where this fact came from" }),
    ).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Source document" })).toBeInTheDocument();
  });

  it("renders a not-found page with a way back for unknown URLs", () => {
    renderAt("/no/such/page");
    expect(screen.getByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to system status" })).toHaveAttribute("href", "/");
  });

  it("offers the UI states preview in development builds", () => {
    renderAt("/dev/states");
    expect(
      screen.getByRole("heading", { level: 1, name: "UI states (development only)" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Nothing here yet" })).toBeInTheDocument();
  });
});
