import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { useLocation } from "react-router";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { apiPath, factHit, passageHit, problem, searchResults } from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { SubjectSearch } from "./SubjectSearch";

const SEARCH = apiPath("/api/v1/subjects/s-1/search");

/** Shows the address, so a test can see what the search keeps there. */
function Address() {
  const location = useLocation();
  return <p data-testid="address">{`${location.pathname}${location.search}`}</p>;
}

function renderSearch(route = "/subjects/s-1/search") {
  return renderWithProviders(
    <>
      <SubjectSearch subjectId="s-1" />
      <Address />
    </>,
    route,
  );
}

/** A fake of the endpoint that records each request's query. */
function serve(
  answer: () => Response | Promise<Response> = () => HttpResponse.json(searchResults()),
) {
  const requests: URLSearchParams[] = [];
  server.use(
    http.get(SEARCH, ({ request }) => {
      requests.push(new URL(request.url).searchParams);
      return answer();
    }),
  );
  return requests;
}

describe("SubjectSearch", () => {
  it("asks for words and makes no request until there are some", async () => {
    const requests = serve();
    const { container } = renderSearch();
    expect(screen.getByRole("heading", { name: "Search this subject" })).toBeInTheDocument();
    // The form is inside the page's search landmark (the <search> element).
    expect(container.querySelector("search form")).not.toBeNull();
    expect(screen.getByLabelText("Words to look for")).toBeInTheDocument();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(requests).toEqual([]);
    await expectNoAxeViolations(container);
  });

  it("searches the subject named, with the words and the default view of facts", async () => {
    const requests = serve(() => HttpResponse.json(searchResults([passageHit()], [factHit()])));
    const { container } = renderSearch();
    await userEvent.type(screen.getByLabelText("Words to look for"), "  chest pain {Enter}");

    expect(await screen.findByRole("heading", { name: "In the documents" })).toBeInTheDocument();
    expect(requests).toHaveLength(1);
    expect(requests[0]?.get("q")).toBe("chest pain");
    expect(requests[0]?.get("limit")).toBe("20");
    // No filter is sent when none was chosen: the API's own default view applies.
    expect(requests[0]?.has("verification_state")).toBe(false);
    expect(requests[0]?.has("document_type")).toBe(false);
    expect(screen.getByTestId("address")).toHaveTextContent("/subjects/s-1/search?q=chest+pain");
    expect(screen.getByRole("status")).toHaveTextContent("1 passage · 1 fact");
    // The two lists are two lists, never one.
    const passages = screen.getByRole("region", { name: "In the documents" });
    const facts = screen.getByRole("region", { name: "Facts" });
    expect(within(passages).getAllByRole("listitem").length).toBeGreaterThan(0);
    expect(within(facts).getByText("Matched in")).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("searches on opening a shared address, and puts the words in the box", async () => {
    const requests = serve(() => HttpResponse.json(searchResults([passageHit()])));
    renderSearch(
      "/subjects/s-1/search?q=chest+pain&type=lab_report&state=confirmed&from=2024-01-01",
    );
    expect(await screen.findByRole("heading", { name: "In the documents" })).toBeInTheDocument();
    expect(screen.getByLabelText("Words to look for")).toHaveValue("chest pain");
    expect(requests[0]?.getAll("document_type")).toEqual(["lab_report"]);
    expect(requests[0]?.getAll("verification_state")).toEqual(["verified", "corrected"]);
    expect(requests[0]?.get("date_from")).toBe("2024-01-01");
  });

  it("says nothing was found, and why a word may be missing, without inventing a result", async () => {
    serve();
    renderSearch("/subjects/s-1/search?q=zzz");
    expect(await screen.findByRole("heading", { name: "Nothing found" })).toBeInTheDocument();
    expect(
      screen.getByText(/check that the versions have been prepared for search/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "In the documents" })).not.toBeInTheDocument();
  });

  it("offers to clear the filters when they may be why nothing was found", async () => {
    const requests = serve();
    renderSearch("/subjects/s-1/search?q=zzz&state=rejected");
    expect(await screen.findByRole("heading", { name: "Nothing found" })).toBeInTheDocument();
    expect(screen.getByText(/with these filters/)).toBeInTheDocument();
    const before = requests.length;
    const emptyState = screen.getByRole("heading", { name: "Nothing found" })
      .parentElement as HTMLElement;
    await userEvent.click(within(emptyState).getByRole("button", { name: "Clear filters" }));
    await waitFor(() => expect(requests.length).toBeGreaterThan(before));
    expect(screen.getByTestId("address")).toHaveTextContent("/subjects/s-1/search?q=zzz");
    expect(screen.getByTestId("address")).not.toHaveTextContent("state=");
  });

  it("says when a list was cut, and how many matched", async () => {
    serve(() =>
      HttpResponse.json(searchResults([passageHit()], [], { passagesTotal: 57, factsTotal: 0 })),
    );
    renderSearch("/subjects/s-1/search?q=pain");
    expect(
      await screen.findByText(
        "Showing the first 1 of 57 passages. Narrow the search to see the rest.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("57 passages · 0 facts");
    expect(screen.getByText("No fact has these words.")).toBeInTheDocument();
  });

  it("changes the search when a filter changes, and keeps it in the address", async () => {
    const requests = serve(() => HttpResponse.json(searchResults([passageHit()])));
    renderSearch("/subjects/s-1/search?q=pain");
    expect(await screen.findByRole("heading", { name: "In the documents" })).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Facts" }), "rejected");
    await waitFor(() =>
      expect(requests.at(-1)?.getAll("verification_state")).toEqual(["rejected"]),
    );
    expect(screen.getByTestId("address")).toHaveTextContent("state=rejected");

    await userEvent.click(screen.getByRole("checkbox", { name: "Laboratory report" }));
    await waitFor(() => expect(requests.at(-1)?.getAll("document_type")).not.toEqual([]));
    expect(requests.at(-1)?.getAll("document_type")).not.toContain("lab_report");
    expect(requests.at(-1)?.getAll("document_type")).toHaveLength(4);
  });

  it("does not send a range that ends before it starts, and says so", async () => {
    const requests = serve(() => HttpResponse.json(searchResults([passageHit()])));
    renderSearch("/subjects/s-1/search?q=pain&from=2024-05-01&to=2024-04-01");
    expect(await screen.findByRole("heading", { name: "In the documents" })).toBeInTheDocument();
    expect(requests[0]?.has("date_from")).toBe(false);
    expect(requests[0]?.has("date_to")).toBe(false);
    expect(
      screen.getByText("The end date is before the start date, so the dates are not applied."),
    ).toBeInTheDocument();
  });

  it("shows the app's own wording when the words cannot be searched, not the server's", async () => {
    serve(() => HttpResponse.json(problem(422, "invalid_query"), { status: 422 }));
    renderSearch("/subjects/s-1/search?q=-pain");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Enter at least one word to look for.");
    expect(alert).not.toHaveTextContent("Server wording");
  });

  it("shows an error with a way to retry when the search fails, and retries", async () => {
    let calls = 0;
    serve(() => {
      calls += 1;
      return calls === 1
        ? HttpResponse.json(problem(500, "internal_error"), { status: 500 })
        : HttpResponse.json(searchResults([passageHit()]));
    });
    renderSearch("/subjects/s-1/search?q=pain");
    expect(await screen.findByText("The search could not be made. Try again.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "In the documents" })).toBeInTheDocument();
  });

  it("shows a loading state while the search is made", async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    serve(async () => {
      await gate;
      return HttpResponse.json(searchResults([passageHit()]));
    });
    renderSearch("/subjects/s-1/search?q=pain");
    expect(await screen.findByText("Searching…", { selector: "p, div, span" })).toBeInTheDocument();
    release();
    expect(await screen.findByRole("heading", { name: "In the documents" })).toBeInTheDocument();
  });

  it("is available in Thai with the same structure", async () => {
    await setLanguage("th");
    try {
      serve(() => HttpResponse.json(searchResults([passageHit()], [factHit()])));
      renderSearch("/subjects/s-1/search?q=pain");
      expect(await screen.findByRole("heading", { name: "ในเอกสาร" })).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "ข้อเท็จจริง" })).toBeInTheDocument();
    } finally {
      await setLanguage("en");
    }
  });
});
