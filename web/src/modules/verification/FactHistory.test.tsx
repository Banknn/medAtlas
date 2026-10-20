import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { apiPath, problem } from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import type { FactHistory as History } from "./api";
import { FactHistory } from "./FactHistory";

const URL = apiPath("/api/v1/facts/f-1/history");

const ATTRIBUTES = {
  polarity: "affirmed",
  experiencer: "subject",
  modality: "actual",
  certainty: "stated",
} as const;

const ORIGINAL = {
  revision_number: 1,
  created_at: "2026-10-14T09:05:00Z",
  written_by: "extraction",
  run_id: "x-1",
  reviewer_id: null,
  content: { fact_type: "condition", condition_text: "chest pain", ...ATTRIBUTES },
} as const;

const CORRECTION = {
  revision_number: 2,
  created_at: "2026-10-16T10:00:00Z",
  written_by: "reviewer",
  run_id: null,
  reviewer_id: "u-1",
  content: { fact_type: "condition", condition_text: "pain in the chest", ...ATTRIBUTES },
} as const;

function decision(overrides: Partial<History["decisions"][number]> = {}) {
  return {
    id: "dec-1",
    fact_id: "f-1",
    decision_number: 1,
    decision: "verify",
    from_state: "unverified",
    to_state: "verified",
    revision_number: 1,
    reviewer_id: "u-1",
    reviewer_label: "Local user",
    reason: null,
    decided_at: "2026-10-16T10:00:00Z",
    ...overrides,
  } satisfies History["decisions"][number];
}

function serve(history: History) {
  server.use(http.get(URL, () => HttpResponse.json(history)));
}

describe("FactHistory", () => {
  it("says nobody has decided a fact nobody has decided, and shows no revisions list for one revision", async () => {
    serve({ decisions: [], revisions: [ORIGINAL] });
    renderWithProviders(<FactHistory factId="f-1" />);
    expect(screen.getByText("Loading the history…")).toBeInTheDocument();
    expect(await screen.findByText("Nobody has decided this fact yet.")).toBeVisible();
    expect(screen.queryByRole("heading", { name: "Revisions" })).toBeNull();
  });

  it("lists each decision with who made it, when, and the reason they gave", async () => {
    serve({
      decisions: [
        decision({
          decision: "reject",
          to_state: "rejected",
          reason: "The note says the opposite",
        }),
        decision({
          id: "dec-2",
          decision_number: 2,
          decision: "reopen",
          from_state: "rejected",
          to_state: "unverified",
        }),
      ],
      revisions: [ORIGINAL],
    });
    renderWithProviders(<FactHistory factId="f-1" />);
    const list = (await screen.findByRole("heading", { name: "Decisions" }))
      .nextElementSibling as HTMLElement;
    const entries = within(list).getAllByRole("listitem");
    expect(entries).toHaveLength(2);
    expect(entries[0]).toHaveTextContent(/Rejected by Local user, /);
    expect(entries[0]).toHaveTextContent("Reason: The note says the opposite");
    expect(entries[1]).toHaveTextContent(/Reopened by Local user, /);
    expect(entries[1]).not.toHaveTextContent("Reason");
  });

  it("puts the model's original beside a reviewer's correction", async () => {
    serve({
      decisions: [
        decision({
          decision: "correct",
          to_state: "corrected",
          revision_number: 2,
          reason: "Wording",
        }),
      ],
      revisions: [ORIGINAL, CORRECTION],
    });
    renderWithProviders(<FactHistory factId="f-1" />);
    const list = (await screen.findByRole("heading", { name: "Revisions" }))
      .nextElementSibling as HTMLElement;
    const [first, second] = within(list).getAllByRole("listitem");
    expect(first).toHaveTextContent("Revision 1, found by the model");
    expect(first).toHaveTextContent("chest pain");
    expect(second).toHaveTextContent("Revision 2, written by a reviewer");
    expect(second).toHaveTextContent("pain in the chest");
  });

  it("shows a reviewer's words as text, never as markup", async () => {
    const words = "<img src=x onerror=alert(1)> <b>bold</b>";
    serve({
      decisions: [decision({ decision: "reject", to_state: "rejected", reason: words })],
      revisions: [ORIGINAL],
    });
    const { container } = renderWithProviders(<FactHistory factId="f-1" />);
    expect(await screen.findByText(words)).toBeVisible();
    expect(container.querySelector("img, b")).toBeNull();
  });

  it("says when the history cannot be loaded and loads it on a second try", async () => {
    serve({ decisions: [], revisions: [ORIGINAL] });
    // Added last, so it answers first: the first request fails, the second one is served.
    server.use(
      http.get(URL, () => HttpResponse.json(problem(500, "internal_error"), { status: 500 }), {
        once: true,
      }),
    );
    renderWithProviders(<FactHistory factId="f-1" />);
    expect(await screen.findByText("The history could not be loaded. Try again.")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Nobody has decided this fact yet.")).toBeVisible();
  });

  it("has no accessibility violations", async () => {
    serve({ decisions: [decision()], revisions: [ORIGINAL, CORRECTION] });
    const { container } = renderWithProviders(<FactHistory factId="f-1" />);
    await screen.findByRole("heading", { name: "Revisions" });
    await expectNoAxeViolations(container);
  });
});
