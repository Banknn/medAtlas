import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { useLocation } from "react-router";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import {
  apiPath,
  factHit,
  hybridHit,
  hybridMeaningHit,
  hybridResults,
  passageHit,
  problem,
  searchResults,
  semanticHit,
  semanticResults,
} from "@/core/test/fixtures";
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

describe("SubjectSearch by meaning", () => {
  it("sends no mode in keyword mode, so the request is what it was before", async () => {
    const requests = serve(() => HttpResponse.json(searchResults([passageHit()])));
    renderSearch("/subjects/s-1/search?q=pain");
    expect(await screen.findByRole("heading", { name: "In the documents" })).toBeInTheDocument();
    expect(requests[0]?.has("mode")).toBe(false);
    expect(screen.getByRole("radio", { name: "By words" })).toBeChecked();
    expect(screen.queryByText(/test-only embedder/)).not.toBeInTheDocument();
  });

  it("asks for the other mode when it is chosen, and keeps it in the address", async () => {
    const requests = serve(
      (() => {
        let calls = 0;
        return () => {
          calls += 1;
          return HttpResponse.json(
            calls === 1 ? searchResults([passageHit()]) : semanticResults([semanticHit()]),
          );
        };
      })(),
    );
    renderSearch("/subjects/s-1/search?q=oedema");
    expect(await screen.findByRole("heading", { name: "In the documents" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "By meaning (test-only)" }));
    await waitFor(() => expect(requests.at(-1)?.get("mode")).toBe("semantic"));
    expect(screen.getByTestId("address")).toHaveTextContent("mode=semantic");
    expect(await screen.findByText(/fake, test-only embedder/)).toBeInTheDocument();
  });

  it("says what compared the passages, how many were compared, and what a similarity is not", async () => {
    serve(() =>
      HttpResponse.json(
        semanticResults([semanticHit()], [factHit()], { embedded: 1, notEmbedded: 3 }),
      ),
    );
    const { container } = renderSearch("/subjects/s-1/search?q=oedema&mode=semantic");
    expect(await screen.findByText(/fake, test-only embedder/)).toBeInTheDocument();
    expect(
      screen.getByText(/A similarity is not a probability, a clinical measurement, or evidence/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Embedder: fake-char-pattern@1 \(fake-embedding\)/)).toHaveTextContent(
      "Test-only",
    );
    const coverage = screen.getByText(/Passages in scope: 1 embedded, 3 not embedded\./);
    expect(coverage).toHaveTextContent("Passages that are not embedded are not compared");
    expect(screen.getByRole("status")).toHaveTextContent("1 passage · 1 fact");
    await expectNoAxeViolations(container);
  });

  it("explains an empty comparison by the coverage, not by missing words", async () => {
    serve(() => HttpResponse.json(semanticResults([], [], { embedded: 0, notEmbedded: 4 })));
    renderSearch("/subjects/s-1/search?q=oedema&mode=semantic");
    expect(await screen.findByText(/No passage in scope is embedded yet/)).toBeInTheDocument();
    expect(screen.getByText("No embedded passage was compared.")).toBeInTheDocument();
  });

  it("shows the hint of the mode in use, and the operators only in keyword mode", async () => {
    serve(() => HttpResponse.json(semanticResults([semanticHit()])));
    renderSearch("/subjects/s-1/search?mode=semantic");
    expect(screen.getByText(/Search operators \(quotation marks/)).toBeInTheDocument();
    expect(screen.queryByText(/write “or” between words/)).not.toBeInTheDocument();
  });

  it("shows the app's wording when an operator is refused, with no way to retry", async () => {
    serve(() => HttpResponse.json(problem(422, "operators_not_supported"), { status: 422 }));
    renderSearch("/subjects/s-1/search?q=-pain&mode=semantic");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("does not support search operators");
    expect(alert).not.toHaveTextContent("Server wording");
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("shows a phrase that cannot be compared as a refusal, not an outage", async () => {
    serve(() => HttpResponse.json(problem(422, "phrase_not_embeddable"), { status: 422 }));
    renderSearch("/subjects/s-1/search?q=l6&mode=semantic");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "cannot be searched by meaning with the test-only embedder",
    );
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("shows an embedder that cannot answer in its own words, with a way to retry", async () => {
    let calls = 0;
    serve(() => {
      calls += 1;
      return calls === 1
        ? HttpResponse.json(problem(503, "embedder_unavailable"), { status: 503 })
        : HttpResponse.json(semanticResults([semanticHit()]));
    });
    renderSearch("/subjects/s-1/search?q=oedema&mode=semantic");
    expect(
      await screen.findByText(
        "The embedder could not give a usable answer. Try again in a moment.",
      ),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "In the documents" })).toBeInTheDocument();
  });

  it("is available in Thai with the same structure", async () => {
    await setLanguage("th");
    try {
      serve(() => HttpResponse.json(semanticResults([semanticHit()])));
      renderSearch("/subjects/s-1/search?q=pain&mode=semantic");
      expect(await screen.findByText(/ตัวสร้างเวกเตอร์จำลองสำหรับการทดสอบ/)).toBeInTheDocument();
      expect(screen.getByRole("radio", { name: "ตามความหมาย (สำหรับทดสอบ)" })).toBeChecked();
    } finally {
      await setLanguage("en");
    }
  });
});

describe("SubjectSearch by both methods", () => {
  it("asks for both methods and keeps the mode in the address", async () => {
    const requests = serve(() => HttpResponse.json(hybridResults([hybridHit()])));
    renderSearch("/subjects/s-1/search?q=oedema&mode=hybrid");
    expect(await screen.findByText(/ranked by combining two lists/)).toBeInTheDocument();
    expect(requests[0]?.get("mode")).toBe("hybrid");
    expect(screen.getByRole("radio", { name: "By words and meaning (test-only)" })).toBeChecked();
  });

  it("changes to both methods from the choice", async () => {
    const requests = serve(() => HttpResponse.json(hybridResults([hybridHit()])));
    renderSearch("/subjects/s-1/search?q=oedema");
    await waitFor(() => expect(requests).toHaveLength(1));
    await userEvent.click(screen.getByRole("radio", { name: "By words and meaning (test-only)" }));
    await waitFor(() => expect(requests.at(-1)?.get("mode")).toBe("hybrid"));
    expect(screen.getByTestId("address")).toHaveTextContent("mode=hybrid");
  });

  it("says that two lists were combined, what compared the passages, and counts what was considered", async () => {
    serve(() =>
      HttpResponse.json(
        hybridResults([hybridHit(), hybridMeaningHit()], [factHit()], {
          total: 7,
          embedded: 5,
          notEmbedded: 2,
        }),
      ),
    );
    const { container } = renderSearch("/subjects/s-1/search?q=oedema&mode=hybrid");
    expect(await screen.findByText(/fake, test-only embedder/)).toBeInTheDocument();
    expect(
      screen.getByText(/A similarity and a combined score are not a probability/),
    ).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("7 passages considered · 1 fact");
    expect(
      screen.getByText(
        "Showing the first 2 of 7 passages that either list placed. Narrow the search to see the rest.",
      ),
    ).toBeInTheDocument();
    const coverage = screen.getByText(/Passages in scope: 5 embedded, 2 not embedded\./);
    expect(coverage).toHaveTextContent("can be found by their words only");
    await expectNoAxeViolations(container);
  });

  it("shows a hit the keyword method placed with its words marked and one that only meaning placed without", async () => {
    serve(() => HttpResponse.json(hybridResults([hybridHit(), hybridMeaningHit()])));
    const { container } = renderSearch("/subjects/s-1/search?q=oedema&mode=hybrid");
    await screen.findByRole("heading", { name: "In the documents" });
    await waitFor(() => expect(container.querySelectorAll("mark")).toHaveLength(1));
    expect(container.querySelector("mark")).toHaveTextContent("chest pain");
    expect(screen.getByText("Swelling of both ankles.")).toBeInTheDocument();
  });

  it("answers in both methods even when no passage is embedded, and says why", async () => {
    serve(() =>
      HttpResponse.json(
        hybridResults(
          [hybridHit({ contributions: [{ method: "keyword", rank: 1, score: 0.42 }] })],
          [],
          { embedded: 0, notEmbedded: 3 },
        ),
      ),
    );
    renderSearch("/subjects/s-1/search?q=pain&mode=hybrid");
    expect(
      await screen.findByText(/No passage in scope is embedded yet, so only the words/),
    ).toBeInTheDocument();
    expect(screen.getByText("Words: rank 1, score 0.42", { exact: false })).toBeInTheDocument();
    expect(screen.queryByText(/nothing could be compared/)).not.toBeInTheDocument();
  });

  it("explains an answer in which neither list placed anything, instead of saying nothing was found", async () => {
    serve(() => HttpResponse.json(hybridResults([], [], { embedded: 0, notEmbedded: 4 })));
    renderSearch("/subjects/s-1/search?q=zzz&mode=hybrid");
    expect(
      await screen.findByText(/Neither list placed a passage: no passage has these words/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Nothing found" })).not.toBeInTheDocument();
  });

  it("shows the hint of both methods, which does not teach the operators", async () => {
    serve(() => HttpResponse.json(hybridResults([hybridHit()])));
    renderSearch("/subjects/s-1/search?mode=hybrid");
    expect(screen.getByText(/combines the two lists/)).toBeInTheDocument();
    expect(screen.queryByText(/write “or” between words/)).not.toBeInTheDocument();
  });

  it("shows the app's wording when an operator is refused, with no way to retry", async () => {
    serve(() => HttpResponse.json(problem(422, "operators_not_supported"), { status: 422 }));
    renderSearch("/subjects/s-1/search?q=-pain&mode=hybrid");
    expect(await screen.findByRole("alert")).toHaveTextContent("does not support search operators");
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("shows an error with a way to retry when the answer cannot be made", async () => {
    serve(() => HttpResponse.json(problem(500, "internal_error"), { status: 500 }));
    renderSearch("/subjects/s-1/search?q=pain&mode=hybrid");
    expect(await screen.findByText("The search could not be made. Try again.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("keeps the other modes as they were when the mode changes between answers", async () => {
    const requests = serve(() => HttpResponse.json(searchResults([passageHit()])));
    renderSearch("/subjects/s-1/search?q=pain");
    expect(await screen.findByRole("heading", { name: "In the documents" })).toBeInTheDocument();
    expect(requests[0]?.has("mode")).toBe(false);
    expect(screen.queryByText(/ranked by combining two lists/)).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("1 passage ·");
  });

  it("is available in Thai with the same structure", async () => {
    await setLanguage("th");
    try {
      serve(() => HttpResponse.json(hybridResults([hybridHit(), hybridMeaningHit()])));
      renderSearch("/subjects/s-1/search?q=pain&mode=hybrid");
      expect(await screen.findByText(/ข้อความเหล่านี้ถูกจัดอันดับโดยรวมสองรายการ/)).toBeInTheDocument();
      expect(screen.getByRole("radio", { name: "ตามถ้อยคำและความหมาย (สำหรับทดสอบ)" })).toBeChecked();
    } finally {
      await setLanguage("en");
    }
  });
});
