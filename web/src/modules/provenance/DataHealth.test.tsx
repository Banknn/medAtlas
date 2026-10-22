import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import i18n from "i18next";
import { HttpResponse, http } from "msw";
import { Route, Routes } from "react-router";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import {
  apiPath,
  CHECK_CODES_FOR_TESTS,
  integrityCheck,
  integrityReport,
  problem,
} from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { DataHealthPage } from "@/pages/DataHealthPage";
import { CHECK_CODES } from "./checks";

const INTEGRITY = apiPath("/api/v1/integrity");
const FACT = "11111111-1111-4111-8111-111111111111";
const SPAN = "22222222-2222-4222-8222-222222222222";

function serve(answer: object | (() => Response | object) = integrityReport()) {
  const requests: URLSearchParams[] = [];
  server.use(
    http.get(INTEGRITY, ({ request }) => {
      requests.push(new URL(request.url).searchParams);
      const result = typeof answer === "function" ? answer() : answer;
      return result instanceof Response ? result : HttpResponse.json(result);
    }),
  );
  return requests;
}

function open() {
  return renderWithProviders(
    <Routes>
      <Route path="/data-health" element={<DataHealthPage />} />
      <Route path="/facts/:factId/provenance" element={<p>The provenance page</p>} />
    </Routes>,
    "/data-health",
  );
}

const failedQuote = {
  "quote.span_text": {
    unit: "spans" as const,
    status: "failed" as const,
    examined: 12,
    violations: 7,
    listed: [
      { record_kind: "source_span" as const, record_id: SPAN, fact_id: FACT },
      {
        record_kind: "source_span" as const,
        record_id: "33333333-3333-4333-8333-333333333333",
        fact_id: null,
      },
    ],
  },
};

describe("the checklist in the interface", () => {
  it("lists exactly the checks the backend has, and each has its text in both languages", () => {
    expect(CHECK_CODES).toEqual(CHECK_CODES_FOR_TESTS);
    expect(new Set(CHECK_CODES).size).toBe(21);
    for (const lng of ["en", "th"]) {
      for (const code of CHECK_CODES) {
        expect(i18n.exists(`health.check.${code}.title`, { lng }), `${lng} ${code} title`).toBe(
          true,
        );
        expect(i18n.exists(`health.check.${code}.what`, { lng }), `${lng} ${code} what`).toBe(true);
      }
    }
  });
});

describe("the data-health page", () => {
  it("asks for the report once, with the limit on what is listed", async () => {
    const requests = serve();
    open();
    await screen.findByText("All checks passed");
    expect(requests).toHaveLength(1);
    expect(requests[0]?.get("limit")).toBe("20");
  });

  it("says when every check passed, how many records each looked at, and what it did not look at", async () => {
    serve();
    open();
    expect(await screen.findByRole("heading", { name: "All checks passed" })).toBeInTheDocument();
    expect(
      screen.getByText("Every check ran and found nothing wrong in the records it examined."),
    ).toBeInTheDocument();
    expect(screen.getByText(/^Checked /)).toBeInTheDocument();
    for (const group of ["Quotes", "Links", "Completeness", "States and decisions"]) {
      expect(screen.getByRole("heading", { name: group })).toBeInTheDocument();
    }
    expect(screen.getAllByRole("heading", { level: 3 })).toHaveLength(21);
    expect(screen.getAllByText("Passed")).toHaveLength(21);
    expect(screen.getAllByText("5 facts examined").length).toBeGreaterThan(0);
    const notCovered = screen
      .getByRole("heading", { name: "Not looked at by these checks" })
      .closest("section") as HTMLElement;
    expect(
      within(notCovered)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual([
      "Concept mappings and the decisions about them",
      "The stored bytes of each document against its content hash",
      "The text of each section against a fresh parse of the document",
      "Whether an extraction is right: a quote can be in the document and a fact can still misread it",
    ]);
  });

  it("says plainly when there was nothing to examine", async () => {
    serve(
      integrityReport(
        Object.fromEntries(CHECK_CODES_FOR_TESTS.map((code) => [code, { examined: 0 }])),
      ),
    );
    open();
    expect(
      await screen.findByText(
        "There were no records to examine yet, so this says nothing about any extraction.",
      ),
    ).toBeInTheDocument();
    expect(screen.getAllByText("0 facts examined").length).toBeGreaterThan(0);
  });

  it("lists the records that broke a check with a way to open the fact, and says when the list is cut", async () => {
    serve(integrityReport(failedQuote));
    open();
    expect(await screen.findByRole("heading", { name: "Problems found" })).toBeInTheDocument();
    expect(screen.getByText(/7 records break the checks/)).toBeInTheDocument();
    expect(screen.queryByText("All checks passed")).not.toBeInTheDocument();
    const row = screen
      .getByRole("heading", { name: "Every quote is the document’s own words" })
      .closest("li") as HTMLElement;
    expect(within(row).getByText("7 found")).toBeInTheDocument();
    expect(within(row).getByText("12 spans examined")).toBeInTheDocument();
    expect(within(row).getByText("Showing 2 of 7")).toBeInTheDocument();
    const items = within(row).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(within(items[0] as HTMLElement).getByText(SPAN)).toBeInTheDocument();
    expect(within(items[0] as HTMLElement).getByText("Span")).toBeInTheDocument();
    expect(
      within(items[0] as HTMLElement).getByRole("link", { name: "See where this fact came from" }),
    ).toHaveAttribute("href", `/facts/${FACT}/provenance`);
    // A record with no fact has nothing to open.
    expect(within(items[1] as HTMLElement).queryByRole("link")).not.toBeInTheDocument();
  });

  it("never shows a check that did not run as a pass", async () => {
    serve(
      integrityReport({
        "state.payload": {
          unit: "calls",
          status: "not_run",
          not_run_reason: "timed_out",
          examined: 0,
        },
      }),
    );
    open();
    expect(
      await screen.findByRole("heading", { name: "Some checks could not run" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/a check that did not run is not a pass/)).toBeInTheDocument();
    expect(screen.queryByText("All checks passed")).not.toBeInTheDocument();
    const row = screen
      .getByRole("heading", { name: "Model call records match what was kept" })
      .closest("li") as HTMLElement;
    expect(within(row).getByText("Not run")).toBeInTheDocument();
    expect(within(row).getByText("The check took too long")).toBeInTheDocument();
    expect(screen.getAllByText("Passed")).toHaveLength(20);
  });

  it("calls the report a failure when a violation was found even though another check did not run", async () => {
    serve(
      integrityReport({
        ...failedQuote,
        "state.payload": {
          unit: "calls",
          status: "not_run",
          not_run_reason: "check_failed",
          examined: 0,
        },
      }),
    );
    open();
    expect(await screen.findByRole("heading", { name: "Problems found" })).toBeInTheDocument();
    expect(screen.getByText("The check failed to run")).toBeInTheDocument();
  });

  it("refuses to say anything about the records when the schema is not up to date", async () => {
    serve(() => HttpResponse.json(problem(503, "schema_out_of_date"), { status: 503 }));
    open();
    expect(
      await screen.findByRole("heading", { name: "The database schema is not up to date" }),
    ).toBeInTheDocument();
    expect(screen.queryByText("All checks passed")).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Quotes" })).not.toBeInTheDocument();
  });

  it("offers a retry after another failure", async () => {
    let attempts = 0;
    serve(() => (attempts++ === 0 ? HttpResponse.error() : integrityReport()));
    open();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The check could not be made. Try again.",
    );
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "All checks passed" })).toBeInTheDocument();
  });

  it("announces that it is checking", () => {
    server.use(http.get(INTEGRITY, () => new Promise(() => {})));
    open();
    expect(screen.getByRole("status")).toHaveTextContent("Checking the records…");
  });

  it("checks again only when asked, keeps the report on screen meanwhile, and shows the new answer", async () => {
    let answers = 0;
    const requests = serve(() => {
      answers += 1;
      return answers === 1 ? integrityReport() : integrityReport(failedQuote);
    });
    open();
    await screen.findByText("All checks passed");
    expect(requests).toHaveLength(1);

    await userEvent.click(screen.getByRole("button", { name: "Check again" }));
    expect(await screen.findByRole("heading", { name: "Problems found" })).toBeInTheDocument();
    expect(requests).toHaveLength(2);
    await waitFor(() => expect(screen.getByRole("button", { name: "Check again" })).toBeEnabled());
  });

  it("shows the code of a check it has no text for, rather than hiding it", async () => {
    serve({
      ...integrityReport(),
      checks: [
        integrityCheck("state.a_new_check", { group: "state", status: "failed", violations: 1 }),
      ],
    });
    open();
    expect(await screen.findByRole("heading", { name: "state.a_new_check" })).toBeInTheDocument();
  });
});

describe("the data-health page is accessible and available in Thai", () => {
  it("has no accessibility violations in English, passed or failed", async () => {
    serve(integrityReport(failedQuote));
    const { container } = open();
    await screen.findByRole("heading", { name: "Problems found" });
    await expectNoAxeViolations(container);
  });

  it("has no accessibility violations in Thai, and says its words in Thai", async () => {
    await setLanguage("th");
    try {
      serve(integrityReport(failedQuote));
      const { container } = open();
      expect(await screen.findByRole("heading", { name: "พบปัญหา" })).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "ความสมบูรณ์ของข้อมูล" })).toBeInTheDocument();
      expect(screen.getByText("ตรวจช่วงข้อความ 12 รายการ")).toBeInTheDocument();
      expect(screen.getByText("แสดง 2 จาก 7")).toBeInTheDocument();
      await expectNoAxeViolations(container);
    } finally {
      await setLanguage("en");
    }
  });
});
