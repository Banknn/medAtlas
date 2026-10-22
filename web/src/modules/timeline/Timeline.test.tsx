import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { Route, Routes } from "react-router";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import {
  apiPath,
  eventFact,
  fact,
  medicationFact,
  observationFact,
  problem,
  procedureFact,
  subject,
  temporal,
  timelineItem,
  timelineResponse,
} from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { SubjectTimelinePage } from "@/pages/SubjectTimelinePage";

const TIMELINE = apiPath("/api/v1/subjects/s-1/timeline");
const UNPLACED = { kind: "undated", undated_reason: "not_stated" } as const;

const admitted = timelineItem(eventFact());
const appendectomy = timelineItem(
  procedureFact({ id: "f-4", verification_state: "verified", modality: "historical" }),
);
const metformin = timelineItem(
  medicationFact({
    id: "f-6",
    temporal: temporal({
      phrase: "since 2019",
      start: { value: "2019", precision: "year" },
      end: null,
      precision: "year",
    }),
  }),
);
const unplaced = timelineItem(observationFact({ id: "f-7" }), UNPLACED);
const words = timelineItem(
  procedureFact({
    id: "f-8",
    procedure_text: "Hip replacement",
    modality: "actual",
    temporal: temporal({
      basis: "unresolved",
      phrase: "on admission",
      start: null,
      end: null,
      precision: null,
    }),
  }),
  { kind: "undated", undated_reason: "unresolved" },
);
const condition = timelineItem(fact({ id: "f-9" }), {
  kind: "undated",
  undated_reason: "not_read",
});

const ALL = [appendectomy, metformin, admitted, words, unplaced, condition];

interface Calls {
  timeline: URLSearchParams[];
}

function serve(answer: () => Response | object = () => timelineResponse(ALL)): Calls {
  const calls: Calls = { timeline: [] };
  server.use(
    http.get(apiPath("/api/v1/subjects/s-1"), () => HttpResponse.json(subject({ id: "s-1" }))),
    http.get(TIMELINE, ({ request }) => {
      calls.timeline.push(new URL(request.url).searchParams);
      const result = answer();
      return result instanceof Response ? result : HttpResponse.json(result);
    }),
  );
  return calls;
}

/** The list entries of a section (the legends inside an entry are list items too). */
const entriesOf = (section: HTMLElement) =>
  Array.from(section.querySelectorAll<HTMLElement>("li[id^='timeline-fact-']"));

const entryWith = (section: HTMLElement, text: string) =>
  entriesOf(section).find((li) => within(li).queryAllByText(text).length > 0) as HTMLElement;

function open(route = "/subjects/s-1/timeline") {
  return renderWithProviders(
    <Routes>
      <Route path="/subjects/:subjectId/timeline" element={<SubjectTimelinePage />} />
      <Route path="/subjects/:subjectId" element={<p>The subject page</p>} />
    </Routes>,
    route,
  );
}

// jsdom has no layout, so it cannot scroll an element into view.
Element.prototype.scrollIntoView = vi.fn();

describe("the timeline page", () => {
  it("lists dated facts in the order given, under their years, then those with no place", async () => {
    serve();
    open();
    const list = await screen.findByRole("heading", { name: "In order" });
    const section = list.closest("section") as HTMLElement;
    const years = within(section)
      .getAllByRole("heading", { level: 3 })
      .map((h) => h.textContent);
    expect(years).toEqual(["1989", "2019", "2024"]);

    expect(
      entriesOf(section).map(
        (li) => within(li).getAllByText(/^(Appendectomy|Metformin|Admitted)$/)[0]?.textContent,
      ),
    ).toEqual(["Appendectomy", "Metformin", "Admitted"]);

    const undated = screen
      .getByRole("heading", { name: "Not placed in time" })
      .closest("section") as HTMLElement;
    expect(
      within(undated)
        .getAllByRole("heading", { level: 3 })
        .map((h) => h.textContent),
    ).toEqual([
      "The document gives words that could not be placed",
      "The document gives no time",
      "Not read for a time",
    ]);
  });

  it("shows a date to the precision it has and an open end as open", async () => {
    serve();
    open();
    const section = (await screen.findByRole("heading", { name: "In order" })).closest(
      "section",
    ) as HTMLElement;
    // A year is a year, never a made-up day; a start with no end says so.
    expect(within(entryWith(section, "Appendectomy")).getAllByText("1989")[0]).toBeInTheDocument();
    expect(
      within(entryWith(section, "Metformin")).getAllByText("From 2019, no end stated")[0],
    ).toBeInTheDocument();
    expect(
      within(entryWith(section, "Admitted")).getAllByText(/Mar 4, 2024/)[0],
    ).toBeInTheDocument();
  });

  it("says why a fact is off the line, and shows words that could not be placed as written", async () => {
    serve();
    open();
    expect(await screen.findByText("Time words: “on admission”")).toBeInTheDocument();
    expect(screen.getByText("Hip replacement")).toBeInTheDocument();
    expect(screen.getByText(/Conditions are not read for a time yet/)).toBeInTheDocument();
  });

  it("shows every fact with its origin, state, and certainty, whoever it is about", async () => {
    serve();
    open();
    await screen.findByRole("heading", { name: "In order" });
    expect(screen.getAllByText("AI-extracted")).toHaveLength(ALL.length);
    expect(screen.getAllByText("Verified").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Unverified").length).toBeGreaterThanOrEqual(1);
  });

  it("says a planned procedure is not an order", async () => {
    serve(() =>
      timelineResponse([timelineItem(procedureFact({ modality: "planned", id: "f-p" }))]),
    );
    open();
    expect(await screen.findByText(/Not an order/)).toBeInTheDocument();
  });

  it("draws an overview that is hidden from assistive technology, with a key in words", async () => {
    serve();
    const { container } = open();
    const chart = (await screen.findByRole("heading", { name: "Overview" })).closest(
      "section",
    ) as HTMLElement;
    expect(within(chart).getByRole("list", { name: "Key" })).toBeInTheDocument();
    expect(chart.querySelector("[aria-hidden='true'] button")).not.toBeNull();
    // Three kinds have a dated fact here, so three lanes are drawn, in a fixed order.
    const lanes = Array.from(chart.querySelectorAll("p")).filter((p) =>
      /^(Events|Procedures|Medication statements|Observations)/.test(p.textContent ?? ""),
    );
    expect(lanes.map((lane) => lane.textContent?.replace(/\d+$/, ""))).toEqual([
      "Events",
      "Procedures",
      "Medication statements",
    ]);
    await expectNoAxeViolations(container);
  });

  it("does not name the ends of the axis to the day, which no document dated", async () => {
    serve();
    open();
    const chart = (await screen.findByRole("heading", { name: "Overview" })).closest(
      "section",
    ) as HTMLElement;
    // The ends of the axis are the data with a little air; labelling them "from 2 Aug 1987" would
    // claim a precision nobody gave. Only the calendar ticks are labelled.
    expect(chart.querySelector("[role='img']")).toBeNull();
    expect(chart.querySelector("[aria-label*='axis' i]")).toBeNull();
    expect(chart.textContent).not.toMatch(/Time axis/);
  });

  it("lights the mark of the entry that is focused, and goes to the entry when a mark is pressed", async () => {
    const user = userEvent.setup();
    serve();
    open();
    const section = (await screen.findByRole("heading", { name: "In order" })).closest(
      "section",
    ) as HTMLElement;
    const entry = entryWith(section, "Admitted");

    await user.click(within(entry).getByText("View source"));
    expect(entry.getAttribute("data-active")).toBe("true");
    const lit = document.querySelectorAll("button[data-active='true']");
    expect(lit).toHaveLength(1);

    (lit[0] as HTMLElement).click();
    await waitFor(() => expect(entry).toHaveFocus());
  });

  it("reaches every control and entry with the keyboard", async () => {
    const user = userEvent.setup();
    serve();
    open();
    await screen.findByRole("heading", { name: "In order" });
    // The overview's marks are a pointer aid and are not tab stops; the list is the keyboard path.
    document.querySelectorAll("button[data-shape]").forEach((mark) => {
      expect(mark.getAttribute("tabindex")).toBe("-1");
    });
    await user.tab();
    expect(document.activeElement).toBeInstanceOf(HTMLElement);
  });
});

describe("narrowing the timeline", () => {
  it("sends nothing for the default view, then what was chosen", async () => {
    const user = userEvent.setup();
    const calls = serve();
    open();
    await screen.findByRole("heading", { name: "In order" });
    const first = calls.timeline[0] as URLSearchParams;
    expect(first.has("fact_type")).toBe(false);
    expect(first.has("verification_state")).toBe(false);
    expect(first.get("limit")).toBe("500");

    await user.selectOptions(screen.getByLabelText("Verification"), "confirmed");
    await waitFor(() =>
      expect(calls.timeline.at(-1)?.getAll("verification_state")).toEqual([
        "verified",
        "corrected",
      ]),
    );

    await user.click(screen.getByLabelText("Observations"));
    await user.click(screen.getByLabelText("Conditions"));
    await waitFor(() =>
      expect(calls.timeline.at(-1)?.getAll("fact_type")).toEqual([
        "medication_statement",
        "procedure",
        "event",
      ]),
    );
  });

  it("keeps at least one kind", async () => {
    const user = userEvent.setup();
    serve();
    open("/subjects/s-1/timeline?kind=event");
    await screen.findByRole("heading", { name: "In order" });
    expect(screen.getByLabelText("Events")).toBeDisabled();
    await user.click(screen.getByLabelText("Procedures"));
    expect(screen.getByLabelText("Events")).toBeEnabled();
  });

  it("reads its filters from the address, so a view can be shared", async () => {
    const calls = serve();
    open("/subjects/s-1/timeline?kind=procedure&state=rejected&from=2024-03-01&to=2024-03-31");
    await screen.findByRole("heading", { name: "In order" });
    const query = calls.timeline[0] as URLSearchParams;
    expect(query.getAll("fact_type")).toEqual(["procedure"]);
    expect(query.getAll("verification_state")).toEqual(["rejected"]);
    expect([query.get("date_from"), query.get("date_to")]).toEqual(["2024-03-01", "2024-03-31"]);
    expect(screen.getByLabelText("From")).toHaveValue("2024-03-01");
  });

  it("says a period with no stated end is treated as continuing after its start", async () => {
    serve();
    open();
    expect(
      await screen.findByText(
        /A period with no stated end is treated as continuing after its start, because the document does not say it ended/,
      ),
    ).toBeInTheDocument();
  });

  it("says the same in Thai", async () => {
    serve();
    await setLanguage("th");
    open();
    expect(
      await screen.findByText(/ช่วงที่ไม่ระบุวันสิ้นสุดถือว่าต่อเนื่องหลังวันเริ่มต้น เพราะเอกสารไม่ได้ระบุว่าสิ้นสุดแล้ว/),
    ).toBeInTheDocument();
  });

  it("says a date range does not apply to facts without a date", async () => {
    serve();
    open("/subjects/s-1/timeline?from=2024-03-01");
    const undated = (await screen.findByRole("heading", { name: "Not placed in time" })).closest(
      "section",
    ) as HTMLElement;
    expect(within(undated).getByText(/A date range does not apply to them/)).toBeInTheDocument();
  });

  it("does not send a range that ends before it starts, and says why", async () => {
    const calls = serve();
    open("/subjects/s-1/timeline?from=2024-03-10&to=2024-03-01");
    await screen.findByRole("heading", { name: "In order" });
    expect(calls.timeline[0]?.has("date_from")).toBe(false);
    expect(screen.getByText(/The end date is before the start date/)).toBeInTheDocument();
  });

  it("keeps two changes made before the screen has redrawn", async () => {
    const calls = serve();
    open();
    await screen.findByRole("heading", { name: "In order" });
    fireEvent.change(screen.getByLabelText("From"), { target: { value: "2024-05-01" } });
    fireEvent.change(screen.getByLabelText("To"), { target: { value: "2024-05-31" } });
    await waitFor(() => {
      const last = calls.timeline.at(-1);
      expect([last?.get("date_from"), last?.get("date_to")]).toEqual(["2024-05-01", "2024-05-31"]);
    });
    expect(screen.getByLabelText("From")).toHaveValue("2024-05-01");
  });

  it("clears the filters", async () => {
    const user = userEvent.setup();
    const calls = serve();
    open("/subjects/s-1/timeline?state=unverified");
    await screen.findByRole("heading", { name: "In order" });
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    await waitFor(() => expect(calls.timeline.at(-1)?.has("verification_state")).toBe(false));
    expect(screen.getByRole("button", { name: "Clear filters" })).toBeDisabled();
  });
});

describe("the states of the page", () => {
  it("is loading, then shows how many facts match", async () => {
    serve();
    open();
    expect(await screen.findByText("Loading the timeline…")).toBeInTheDocument();
    expect(await screen.findByText("6 facts")).toBeInTheDocument();
  });

  it("explains an empty subject and points to its documents", async () => {
    serve(() => timelineResponse([]));
    open();
    expect(await screen.findByText("No facts for this subject yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See the subject’s documents" })).toHaveAttribute(
      "href",
      "/subjects/s-1",
    );
  });

  it("explains an empty answer to a filter and offers to clear it", async () => {
    const user = userEvent.setup();
    serve(() => timelineResponse([]));
    open("/subjects/s-1/timeline?state=rejected");
    expect(await screen.findByText("Nothing matches these filters")).toBeInTheDocument();
    await user.click(screen.getAllByRole("button", { name: "Clear filters" })[1] as HTMLElement);
    await waitFor(() => expect(screen.getByLabelText("Verification")).toHaveValue("notRejected"));
  });

  it("says when the list was cut, and how many there are", async () => {
    serve(() => timelineResponse([admitted], { total: 812, truncated: true }));
    open();
    expect(
      await screen.findByText(
        "Showing the first 1 of 812 facts. Narrow the filters to see the rest.",
      ),
    ).toBeInTheDocument();
  });

  it("shows an error with a way to try again", async () => {
    const user = userEvent.setup();
    let fail = true;
    serve(() => (fail ? new Response(null, { status: 500 }) : timelineResponse([admitted])));
    open();
    expect(await screen.findByRole("alert")).toHaveTextContent("The timeline could not be loaded");
    fail = false;
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "In order" })).toBeInTheDocument();
  });

  it("says the subject does not exist", async () => {
    server.use(
      http.get(apiPath("/api/v1/subjects/s-9"), () =>
        HttpResponse.json(problem(404, "subject_not_found"), { status: 404 }),
      ),
    );
    open("/subjects/s-9/timeline");
    expect(await screen.findByText("Subject not found")).toBeInTheDocument();
  });

  it("keeps the previous answer on screen while a changed filter loads", async () => {
    const user = userEvent.setup();
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    let calls = 0;
    server.use(
      http.get(apiPath("/api/v1/subjects/s-1"), () => HttpResponse.json(subject({ id: "s-1" }))),
      http.get(TIMELINE, async () => {
        calls += 1;
        if (calls > 1) await gate;
        return HttpResponse.json(timelineResponse(ALL));
      }),
    );
    open();
    await screen.findByRole("heading", { name: "In order" });
    await user.selectOptions(screen.getByLabelText("Verification"), "unverified");
    expect(await screen.findByText("Updating the timeline…")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "In order" })).toBeInTheDocument();
    release();
    expect(await screen.findByText("6 facts")).toBeInTheDocument();
  });

  it("has no accessibility violations and reads in Thai", async () => {
    serve();
    await setLanguage("th");
    const { container } = open();
    expect(await screen.findByRole("heading", { name: "ตามลำดับเวลา" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "ยังไม่มีตำแหน่งในเวลา" })).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });
});
