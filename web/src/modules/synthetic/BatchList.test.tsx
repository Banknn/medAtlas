import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { apiPath, page, syntheticBatch } from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { BatchList } from "./BatchList";

const ENDPOINT = apiPath("/api/v1/synthetic/batches");

describe("BatchList", () => {
  it("shows a loading state while the request is in flight", () => {
    server.use(http.get(ENDPOINT, () => new Promise(() => undefined)));
    renderWithProviders(<BatchList />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading batches…");
  });

  it("lists each batch with its settings and how much of it exists", async () => {
    server.use(
      http.get(ENDPOINT, () =>
        HttpResponse.json(
          page([
            syntheticBatch({ id: "b-2", label: "generated-seed2", seed: 2, noise_level: 3 }),
            syntheticBatch({
              id: "b-1",
              label: "hand-authored-fixtures-v1",
              source: "hand_authored",
              purpose: "research",
              seed: null,
              subject_count: null,
              documents_per_subject: null,
              noise_level: null,
              subjects: 3,
              documents: 6,
            }),
          ]),
        ),
      ),
    );
    const { container } = renderWithProviders(<BatchList />);

    const list = await screen.findByRole("list", { name: "Synthetic batches, newest first" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("generated-seed2");
    expect(rows[0]).toHaveTextContent("Used for evaluation");
    expect(rows[0]).toHaveTextContent("Seed 2, noise level 3, 4 documents per subject");
    expect(rows[0]).toHaveTextContent("3 of 3 subjects, 12 of 12 documents");
    expect(rows[0]).toHaveTextContent("Complete");
    expect(
      within(rows[0] as HTMLElement).getByRole("link", { name: "View its subjects" }),
    ).toHaveAttribute("href", "/subjects?batch=b-2");
    expect(rows[1]).toHaveTextContent("Used for research (demo)");
    expect(rows[1]).toHaveTextContent("Hand-written sample files");
    expect(rows[1]).toHaveTextContent("3 subjects, 6 documents");
    await expectNoAxeViolations(container);
  });

  it("says plainly when a batch did not finish, and how to finish it", async () => {
    server.use(
      http.get(ENDPOINT, () =>
        HttpResponse.json(page([syntheticBatch({ subjects: 2, documents: 8, complete: false })])),
      ),
    );
    renderWithProviders(<BatchList />);
    const row = (await screen.findAllByRole("listitem"))[0] as HTMLElement;
    expect(row).toHaveTextContent("2 of 3 subjects, 8 of 12 documents");
    expect(row).toHaveTextContent("Not finished: generate again with the same settings");
    expect(row).not.toHaveTextContent("Complete");
  });

  it("explains an empty list and what to do about it", async () => {
    server.use(http.get(ENDPOINT, () => HttpResponse.json(page([]))));
    renderWithProviders(<BatchList />);
    expect(await screen.findByRole("heading", { name: "No batches yet" })).toBeInTheDocument();
    expect(screen.getByText(/Generate a batch/)).toBeInTheDocument();
  });

  it("shows an error with retry, and recovers", async () => {
    server.use(http.get(ENDPOINT, () => new HttpResponse(null, { status: 500 })));
    renderWithProviders(<BatchList />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Batches could not be loaded");

    server.use(http.get(ENDPOINT, () => HttpResponse.json(page([syntheticBatch()]))));
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/generated-template-v1-seed1/)).toBeInTheDocument();
  });

  it("loads the next page on request, using the cursor the server gave", async () => {
    const cursors: (string | null)[] = [];
    server.use(
      http.get(ENDPOINT, ({ request }) => {
        const cursor = new URL(request.url).searchParams.get("cursor");
        cursors.push(cursor);
        return HttpResponse.json(
          cursor
            ? page([syntheticBatch({ id: "b-1", label: "older-batch" })])
            : page([syntheticBatch({ id: "b-2", label: "newer-batch" })], "next-page"),
        );
      }),
    );
    renderWithProviders(<BatchList />);
    expect(await screen.findByText("newer-batch")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(await screen.findByText("older-batch")).toBeInTheDocument();
    expect(cursors).toEqual([null, "next-page"]);
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  });
});
