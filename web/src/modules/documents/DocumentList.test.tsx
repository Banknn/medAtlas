import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { apiPath, document, page, version } from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { DocumentFilter } from "./DocumentFilter";
import { DocumentList } from "./DocumentList";

const ENDPOINT = apiPath("/api/v1/documents");

const assigned = document({
  id: "d-2",
  subject_id: "s-1",
  subject_display_label: "SYN-0001",
  subject_state: "assigned",
  document_type: "lab_report",
  source_description: "Synthetic lab report",
  version_count: 2,
  latest_version: version({ id: "v-3", document_id: "d-2", original_filename: "lab.txt" }),
});
const loose = document({ id: "d-1" });

describe("DocumentList", () => {
  it("shows a loading state while the request is in flight", () => {
    server.use(http.get(ENDPOINT, () => new Promise(() => undefined)));
    renderWithProviders(<DocumentList filters={{}} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading documents…");
  });

  it("lists documents with their type, subject or unassigned state, and version count", async () => {
    server.use(http.get(ENDPOINT, () => HttpResponse.json(page([assigned, loose]))));
    const { container } = renderWithProviders(<DocumentList filters={{}} />);

    const list = await screen.findByRole("list", { name: "Documents, newest first" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(2);

    const [first, second] = rows as [HTMLElement, HTMLElement];
    expect(within(first).getByRole("link", { name: "lab.txt" })).toHaveAttribute(
      "href",
      "/documents/d-2",
    );
    expect(first).toHaveTextContent("Synthetic lab report");
    expect(first).toHaveTextContent("Laboratory report");
    expect(within(first).getByRole("link", { name: "SYN-0001" })).toHaveAttribute(
      "href",
      "/subjects/s-1",
    );
    expect(first).toHaveTextContent("2 versions");
    // Each value is read out with the name of its column.
    expect(first).toHaveTextContent("Type: Laboratory report");

    // "Unassigned" is shown in words, as a state, with no subject link.
    expect(second).toHaveTextContent("Unassigned");
    expect(within(second).queryByRole("link", { name: /SYN/ })).not.toBeInTheDocument();
    expect(second).toHaveTextContent("1 version");
    expect(second).not.toHaveTextContent("1 versions");
    await expectNoAxeViolations(container);
  });

  it("asks the server only for what was filtered", async () => {
    const queries: string[] = [];
    server.use(
      http.get(ENDPOINT, ({ request }) => {
        queries.push(new URL(request.url).search);
        return HttpResponse.json(page([]));
      }),
    );
    renderWithProviders(<DocumentList filters={{ subjectId: "s-1", state: "assigned" }} />);
    await screen.findByRole("heading", { name: "No assigned documents" });
    expect(queries).toHaveLength(1);
    const params = new URLSearchParams(queries[0]);
    expect(params.get("subject_id")).toBe("s-1");
    expect(params.get("subject_state")).toBe("assigned");
  });

  it.each([
    [undefined, "No documents yet"],
    ["unassigned" as const, "No unassigned documents"],
    ["assigned" as const, "No assigned documents"],
  ])("explains an empty list for the filter %s", async (state, title) => {
    server.use(http.get(ENDPOINT, () => HttpResponse.json(page([]))));
    renderWithProviders(<DocumentList filters={{ state }} />);
    expect(await screen.findByRole("heading", { name: title })).toBeInTheDocument();
  });

  it("can leave out the subject column on a subject's own page", async () => {
    server.use(http.get(ENDPOINT, () => HttpResponse.json(page([assigned]))));
    renderWithProviders(<DocumentList filters={{ subjectId: "s-1" }} showSubject={false} />);
    await screen.findByRole("list", { name: "Documents, newest first" });
    expect(screen.queryByText("Subject")).not.toBeInTheDocument(); // no column heading for it
    expect(screen.queryByText(/^Subject:/)).not.toBeInTheDocument(); // and no value for it
    expect(screen.getByText(/^Type:/)).toBeInTheDocument(); // the other columns remain
  });

  it("shows an error with retry, and recovers", async () => {
    server.use(http.get(ENDPOINT, () => new HttpResponse(null, { status: 500 })));
    renderWithProviders(<DocumentList filters={{}} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Documents could not be loaded");

    server.use(http.get(ENDPOINT, () => HttpResponse.json(page([loose]))));
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("link", { name: "discharge-summary.txt" })).toBeInTheDocument();
  });

  it("loads the next page with the cursor the server gave", async () => {
    const cursors: (string | null)[] = [];
    server.use(
      http.get(ENDPOINT, ({ request }) => {
        const cursor = new URL(request.url).searchParams.get("cursor");
        cursors.push(cursor);
        return HttpResponse.json(cursor ? page([loose]) : page([assigned], "more"));
      }),
    );
    renderWithProviders(<DocumentList filters={{}} />);
    await screen.findByRole("link", { name: "lab.txt" });
    await userEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(await screen.findByRole("link", { name: "discharge-summary.txt" })).toBeInTheDocument();
    expect(cursors).toEqual([null, "more"]);
  });
});

describe("DocumentFilter", () => {
  it("marks the current filter and links to the others", () => {
    renderWithProviders(<DocumentFilter value="unassigned" />);
    const nav = screen.getByRole("navigation", { name: "Show" });
    expect(within(nav).getByRole("link", { name: "Unassigned" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(nav).getByRole("link", { name: "All" })).not.toHaveAttribute("aria-current");
    expect(within(nav).getByRole("link", { name: "All" })).toHaveAttribute("href", "/documents");
    expect(within(nav).getByRole("link", { name: "Assigned" })).toHaveAttribute(
      "href",
      "/documents?state=assigned",
    );
  });

  it("marks All when no filter is set", () => {
    renderWithProviders(<DocumentFilter value={undefined} />);
    expect(screen.getByRole("link", { name: "All" })).toHaveAttribute("aria-current", "page");
  });
});
