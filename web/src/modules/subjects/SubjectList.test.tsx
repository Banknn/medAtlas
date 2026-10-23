import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { apiPath, page, subject } from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { SubjectList } from "./SubjectList";

const ENDPOINT = apiPath("/api/v1/subjects");

describe("SubjectList", () => {
  it("shows a loading state while the request is in flight", () => {
    server.use(http.get(ENDPOINT, () => new Promise(() => undefined)));
    renderWithProviders(<SubjectList />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading subjects…");
  });

  it("lists subjects with their recorded demographics, each linking to its page", async () => {
    server.use(
      http.get(ENDPOINT, () =>
        HttpResponse.json(
          page([
            subject({
              id: "s-2",
              display_label: "SYN-0002",
              recorded_sex: "female",
              birth_date: { value: "1958", precision: "year" },
            }),
            subject({ id: "s-1", display_label: "SYN-0001" }),
          ]),
        ),
      ),
    );
    const { container } = renderWithProviders(<SubjectList />);

    const list = await screen.findByRole("list", { name: "Subjects, newest first" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(2);
    expect(within(rows[0] as HTMLElement).getByRole("link", { name: "SYN-0002" })).toHaveAttribute(
      "href",
      "/subjects/s-2",
    );
    expect(rows[0]).toHaveTextContent("Female");
    expect(rows[0]).toHaveTextContent("1958"); // a year-only date is shown as a year
    // Each value is read out with the name of its column, so nothing depends on seeing a heading.
    expect(rows[0]).toHaveTextContent("Recorded sex: Female");
    expect(rows[1]).toHaveTextContent("Not recorded");
    await expectNoAxeViolations(container);
  });

  it("explains an empty list and what to do about it", async () => {
    server.use(http.get(ENDPOINT, () => HttpResponse.json(page([]))));
    renderWithProviders(<SubjectList />);
    expect(await screen.findByRole("heading", { name: "No subjects yet" })).toBeInTheDocument();
    expect(screen.getByText(/Create a synthetic subject/)).toBeInTheDocument();
  });

  it("shows an error with retry, and recovers", async () => {
    server.use(http.get(ENDPOINT, () => new HttpResponse(null, { status: 500 })));
    renderWithProviders(<SubjectList />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Subjects could not be loaded");

    server.use(http.get(ENDPOINT, () => HttpResponse.json(page([subject()]))));
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("link", { name: "SYN-0001" })).toBeInTheDocument();
  });

  it("loads the next page on request, using the cursor the server gave", async () => {
    const cursors: (string | null)[] = [];
    server.use(
      http.get(ENDPOINT, ({ request }) => {
        const cursor = new URL(request.url).searchParams.get("cursor");
        cursors.push(cursor);
        return HttpResponse.json(
          cursor
            ? page([subject({ id: "s-1", display_label: "SYN-0001" })])
            : page([subject({ id: "s-2", display_label: "SYN-0002" })], "next-page"),
        );
      }),
    );
    renderWithProviders(<SubjectList />);

    await screen.findByRole("link", { name: "SYN-0002" });
    expect(screen.queryByRole("link", { name: "SYN-0001" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Load more" }));

    expect(await screen.findByRole("link", { name: "SYN-0001" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "SYN-0002" })).toBeInTheDocument();
    expect(cursors).toEqual([null, "next-page"]);
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  });

  it("marks an evaluation subject, which only a batch's own list shows", async () => {
    server.use(
      http.get(ENDPOINT, () =>
        HttpResponse.json(
          page([
            subject({
              id: "s-2",
              display_label: "GEN-1-0001",
              purpose: "evaluation",
              synthetic_batch_id: "b-1",
            }),
            subject({ id: "s-1", display_label: "SYN-0001" }),
          ]),
        ),
      ),
    );
    renderWithProviders(<SubjectList batchId="b-1" />);
    const rows = await screen.findAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("GEN-1-0001");
    expect(rows[0]).toHaveTextContent("Evaluation subject");
    expect(rows[1]).not.toHaveTextContent("Evaluation subject");
  });

  it("asks only for the batch's subjects when given a batch, and for none by default", async () => {
    const asked: (string | null)[] = [];
    server.use(
      http.get(ENDPOINT, ({ request }) => {
        asked.push(new URL(request.url).searchParams.get("synthetic_batch_id"));
        return HttpResponse.json(page([subject()]));
      }),
    );
    const first = renderWithProviders(<SubjectList />);
    await screen.findByRole("link", { name: "SYN-0001" });
    first.unmount();
    renderWithProviders(<SubjectList batchId="b-7" />);
    await screen.findByRole("link", { name: "SYN-0001" });
    expect(asked).toEqual([null, "b-7"]);
  });
});
