import { defaultScheduler, notifyManager } from "@tanstack/react-query";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { Route, Routes } from "react-router";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import {
  apiPath,
  failedRun,
  page,
  problem,
  processingRun,
  queuedRun,
  segment,
  version,
} from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { VersionViewer } from "./VersionViewer";

// Polling is fast in tests, so a change in the fake server shows up within a few milliseconds.
vi.mock("./polling", () => ({ PARSE_POLL_INTERVAL_MS: 20 }));

type Run = ReturnType<typeof processingRun>;
type Segment = ReturnType<typeof segment>;

const BASE = apiPath("/api/v1/documents/d-1/versions/v-1");
const RUNS = apiPath("/api/v1/processing-runs");
const ROUTE = "/documents/d-1/versions/v-1";

/** What a test can look at, and change to move the fake server on, as the worker would. */
interface FakeServer {
  /** Newest first, as the API lists them. */
  runs: Run[];
  /** The segments of each successful parse, by run id. */
  segments: Record<string, Segment[]>;
  pageSize: number;
  runRequests: URLSearchParams[];
  segmentRequests: URLSearchParams[];
  startRequests: number;
  /** What a "start parse" request answers with. */
  onStart: () => { run: Run; status: number };
}

/**
 * A fake of the endpoints the viewer talks to, behaving like the real ones: runs newest first,
 * segments paged by ordinal, the latest successful parse by default, `404 parse_not_found` otherwise.
 */
function serve(initial: Partial<FakeServer> = {}): FakeServer {
  const state: FakeServer = {
    runs: [],
    segments: {},
    pageSize: 100,
    runRequests: [],
    segmentRequests: [],
    startRequests: 0,
    onStart: () => {
      throw new Error("this test did not expect a parse to be started");
    },
    ...initial,
  };
  server.use(
    http.get(BASE, () => HttpResponse.json(version())),
    http.get(RUNS, ({ request }) => {
      state.runRequests.push(new URL(request.url).searchParams);
      return HttpResponse.json(page(state.runs));
    }),
    http.post(`${BASE}/parse`, () => {
      state.startRequests += 1;
      const { run, status } = state.onStart();
      return HttpResponse.json(run, { status });
    }),
    http.get(`${BASE}/segments`, ({ request }) => {
      const params = new URL(request.url).searchParams;
      state.segmentRequests.push(params);
      const wanted = params.get("parse_run_id");
      const run = wanted
        ? state.runs.find((r) => r.id === wanted)
        : state.runs.find((r) => r.status === "succeeded");
      if (run?.status !== "succeeded") {
        return HttpResponse.json(problem(404, "parse_not_found"), { status: 404 });
      }
      const after = Number(params.get("cursor") ?? 0);
      const rest = (state.segments[run.id] ?? []).filter((s) => s.ordinal > after);
      const items = rest.slice(0, state.pageSize);
      const last = items.at(-1);
      return HttpResponse.json({
        parse_run: run,
        items,
        next_cursor: rest.length > items.length && last ? String(last.ordinal) : null,
      });
    }),
  );
  return state;
}

/** A small parsed document: a section holding two paragraphs and a subsection. */
const OUTLINE: Segment[] = [
  segment({ id: "s-1", kind: "section", ordinal: 1, path: "s1", text: "Visit" }),
  segment({ id: "s-2", ordinal: 2, path: "s1/p1", parent_id: "s-1", text: "First paragraph." }),
  segment({
    id: "s-3",
    ordinal: 3,
    path: "s1/p2",
    parent_id: "s-1",
    text: "Second paragraph,\nover two lines.",
  }),
  segment({
    id: "s-4",
    kind: "section",
    ordinal: 4,
    path: "s1/s1",
    parent_id: "s-1",
    text: "Plan",
  }),
  segment({
    id: "s-5",
    ordinal: 5,
    path: "s1/s1/p1",
    parent_id: "s-4",
    text: "Review in a month.",
  }),
];

function renderViewer(route = ROUTE) {
  return renderWithProviders(
    <Routes>
      <Route
        path="/documents/:documentId/versions/:versionId"
        element={<VersionViewer documentId="d-1" versionId="v-1" />}
      />
    </Routes>,
    route,
  );
}

/** The parse status panel. The history repeats each run's status, so status text is looked up here. */
async function panel(name = "Parsing") {
  return within(await screen.findByRole("region", { name }));
}

describe("VersionViewer: before anything is parsed", () => {
  it("says the version has not been parsed, offers to parse it, and asks for no text", async () => {
    const fake = serve();
    const { container } = renderViewer();

    expect(
      await screen.findByRole("heading", { level: 1, name: "discharge-summary.txt" }),
    ).toBeInTheDocument();
    expect(await (await panel()).findByText("Not parsed yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Parse this version" })).toBeEnabled();
    expect(screen.getByRole("heading", { name: "Nothing to read yet" })).toBeInTheDocument();
    expect(screen.getByText("This version has not been parsed yet.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to document" })).toHaveAttribute(
      "href",
      "/documents/d-1",
    );

    // No parse exists, so the screen does not ask for text it knows is not there.
    expect(fake.segmentRequests).toEqual([]);
    expect(fake.runRequests[0]?.get("document_version_id")).toBe("v-1");
    expect(fake.runRequests[0]?.get("stage")).toBe("parse");
    await expectNoAxeViolations(container);
  });

  it("states that the text is shown as written and nothing is interpreted", async () => {
    serve();
    renderViewer();
    expect(await screen.findByText(/nothing is interpreted or added/)).toBeInTheDocument();
  });

  it("says no document date was recorded, and that relative times stay as written", async () => {
    serve();
    renderViewer();
    expect(
      await screen.findByText(
        "No document date was recorded for this version, so times such as “two weeks ago” are kept as written and not worked out.",
      ),
    ).toBeInTheDocument();
  });

  it("shows the document date as recorded, to the precision it was recorded with", async () => {
    serve();
    server.use(
      http.get(BASE, () =>
        HttpResponse.json(version({ document_date: { value: "2024-03", precision: "month" } })),
      ),
    );
    renderViewer();
    expect(
      await screen.findByText(
        "Document date as recorded: March 2024. Times such as “two weeks ago” are worked out from it.",
      ),
    ).toBeInTheDocument();
  });
});

describe("VersionViewer: starting a parse and following it", () => {
  it("queues the parse and shows that it waits for the worker, with no way to start another", async () => {
    const fake = serve();
    fake.onStart = () => {
      const run = queuedRun({ id: "r-new" });
      fake.runs = [run];
      return { run, status: 202 };
    };
    renderViewer();

    await userEvent.click(await screen.findByRole("button", { name: "Parse this version" }));

    expect(await (await panel()).findByText("Waiting for the worker")).toBeInTheDocument();
    expect(fake.startRequests).toBe(1);
    expect(screen.getByText(/the worker may not be running/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Parse/ })).not.toBeInTheDocument();
    expect(
      screen.getByText("The text will appear here when parsing has finished."),
    ).toBeInTheDocument();
  });

  it("follows the run until it has succeeded, then shows the text and stops asking", async () => {
    const fake = serve({ runs: [queuedRun({ id: "r-1" })] });
    renderViewer();
    expect(await (await panel()).findByText("Waiting for the worker")).toBeInTheDocument();

    // The worker picks it up ...
    fake.runs = [processingRun({ id: "r-1", status: "running", finished_at: null })];
    expect(await (await panel()).findByText("Parsing…")).toBeInTheDocument();

    // ... and finishes it.
    fake.runs = [processingRun({ id: "r-1" })];
    fake.segments["r-1"] = OUTLINE;
    expect(await (await panel()).findByText("Parsed")).toBeInTheDocument();
    expect(await screen.findByText("First paragraph.")).toBeInTheDocument();

    // Once nothing is unfinished it stops polling.
    await new Promise((resolve) => setTimeout(resolve, 100));
    const asked = fake.runRequests.length;
    await new Promise((resolve) => setTimeout(resolve, 100));
    expect(fake.runRequests.length).toBe(asked);
  });

  it("says a retry is under way after a failed attempt, as attempt 2", async () => {
    serve({
      runs: [
        queuedRun({ id: "r-2", attempt: 2, retry_of_run_id: "r-1" }),
        failedRun({ id: "r-1", error_code: "internal_error" }),
      ],
    });
    renderViewer();
    const status = await panel();
    expect(await status.findByText("Waiting for the worker")).toBeInTheDocument();
    expect(status.getByText("Attempt 2")).toBeInTheDocument();
  });

  it("explains it, instead of starting a second parse, when the version is already parsed", async () => {
    const done = processingRun({ id: "r-1" });
    const fake = serve({ runs: [done], segments: { "r-1": OUTLINE } });
    fake.onStart = () => ({ run: done, status: 200 });
    renderViewer();

    await userEvent.click(await screen.findByRole("button", { name: "Parse again" }));
    expect(
      await screen.findByText(
        "This version is already parsed with the current parser. Nothing changed.",
      ),
    ).toBeInTheDocument();
  });

  it("shows the app's own wording when parsing cannot be started", async () => {
    serve();
    server.use(
      http.post(`${BASE}/parse`, () =>
        HttpResponse.json(problem(404, "document_version_not_found"), { status: 404 }),
      ),
    );
    renderViewer();
    await userEvent.click(await screen.findByRole("button", { name: "Parse this version" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("That version no longer exists.");
    expect(alert).not.toHaveTextContent("Server wording");
    // The button comes back so the person can try again.
    expect(screen.getByRole("button", { name: "Parse this version" })).toBeEnabled();
  });
});

describe("VersionViewer: reading the text", () => {
  it("shows sections as headings, paragraphs as text, indented by depth, in reading order", async () => {
    serve({ runs: [processingRun()], segments: { "r-1": OUTLINE } });
    const { container } = renderViewer();

    const text = await screen.findByRole("article", {
      name: "Sections and paragraphs, in reading order",
    });
    // The page's own headings are levels 1 and 2, so the document's sections start at level 3.
    expect(within(text).getByRole("heading", { level: 3, name: "Visit" })).toBeInTheDocument();
    expect(within(text).getByRole("heading", { level: 4, name: "Plan" })).toBeInTheDocument();
    expect(within(text).getByText("First paragraph.")).toBeInTheDocument();
    expect(within(text).getByText("Review in a month.")).toBeInTheDocument();

    const order = Array.from(text.querySelectorAll("h3, h4, p")).map((el) => el.textContent);
    expect(order).toEqual([
      "Visit",
      "First paragraph.",
      "Second paragraph,\nover two lines.",
      "Plan",
      "Review in a month.",
    ]);
    // Line breaks as written are in the text (the stylesheet keeps them on screen; jsdom has no CSS).
    expect(within(text).getByText(/over two lines/).textContent).toBe(
      "Second paragraph,\nover two lines.",
    );
    await expectNoAxeViolations(container);
  });

  it("shows which parser produced the text and when", async () => {
    serve({ runs: [processingRun()], segments: { "r-1": OUTLINE } });
    renderViewer();
    expect(await screen.findByText(/Parsed with plain_text 1, finished/)).toBeInTheDocument();
    expect(screen.queryByText(/not the most recent successful parse/)).not.toBeInTheDocument();
  });

  it("shows a document's text as text, never as markup", async () => {
    serve({
      runs: [processingRun()],
      segments: {
        "r-1": [
          segment({ id: "x-1", text: "<img src=x onerror=alert(1)> and <script>bad()</script>" }),
          segment({
            id: "x-2",
            ordinal: 2,
            path: "p2",
            text: "**not bold** and [not a link](http://x)",
          }),
        ],
      },
    });
    const { container } = renderViewer();
    expect(await screen.findByText(/<img src=x onerror=alert\(1\)>/)).toBeInTheDocument();
    expect(screen.getByText("**not bold** and [not a link](http://x)")).toBeInTheDocument();
    expect(container.querySelector("img, script, strong, article a")).toBeNull();
  });

  it("lets the text of any language set its own direction", async () => {
    serve({
      runs: [processingRun()],
      segments: { "r-1": [segment({ text: "ผู้ป่วยสังเคราะห์ มีไข้เล็กน้อย" })] },
    });
    renderViewer();
    expect(await screen.findByText("ผู้ป่วยสังเคราะห์ มีไข้เล็กน้อย")).toHaveAttribute("dir", "auto");
  });

  it("shows a loading state while the text arrives, then the text", async () => {
    serve({ runs: [processingRun()], segments: { "r-1": OUTLINE } });
    // Hold the answer back, then let it through. A request still waiting when the test ends is
    // aborted by the cleanup, which destroys its pooled socket; the test runner's network mock
    // then passes a spare connection through to the real network, and that connection's late
    // DNS failure can land on a request of a later test ("The version could not be loaded").
    let release = () => {};
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    server.use(
      http.get(`${BASE}/segments`, async () => {
        await held; // answers nothing, so the request falls through to the handler from serve()
      }),
    );
    renderViewer();
    expect(await screen.findByText("Loading text…")).toBeInTheDocument();

    release();
    expect(await screen.findByText("First paragraph.")).toBeInTheDocument();
  });

  it("says when a parse found no text", async () => {
    serve({ runs: [processingRun()], segments: { "r-1": [] } });
    renderViewer();
    expect(
      await screen.findByRole("heading", { name: "This parse found no text" }),
    ).toBeInTheDocument();
  });

  it("shows an error with retry when the text cannot be loaded, and recovers", async () => {
    const fake = serve({ runs: [processingRun()], segments: { "r-1": OUTLINE } });
    server.use(http.get(`${BASE}/segments`, () => new HttpResponse(null, { status: 500 })));
    renderViewer();
    expect(await screen.findByText("The text could not be loaded. Try again.")).toBeInTheDocument();

    serve({ runs: fake.runs, segments: fake.segments });
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("First paragraph.")).toBeInTheDocument();
  });

  it("pages a long document and keeps what is already shown when more is loaded", async () => {
    const many = Array.from({ length: 5 }, (_, n) =>
      segment({ id: `m-${n}`, ordinal: n + 1, path: `p${n + 1}`, text: `Paragraph ${n + 1}.` }),
    );
    const fake = serve({ runs: [processingRun()], segments: { "r-1": many }, pageSize: 2 });
    renderViewer();

    expect(await screen.findByText("Paragraph 2.")).toBeInTheDocument();
    expect(screen.queryByText("Paragraph 3.")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(await screen.findByText("Paragraph 4.")).toBeInTheDocument();
    expect(screen.getByText("Paragraph 1.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(await screen.findByText("Paragraph 5.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
    expect(fake.segmentRequests.map((p) => p.get("cursor"))).toEqual([null, "2", "4"]);
  });
});

describe("VersionViewer: a parse that failed", () => {
  it("says so in the app's own words, by error code, and offers to try again", async () => {
    const fake = serve({ runs: [failedRun({ id: "r-1", error_code: "source_unavailable" })] });
    const { container } = renderViewer();

    const status = await panel();
    expect(await status.findByText("Parsing failed")).toBeInTheDocument();
    expect(
      status.getByText(/could not be read, or it no longer matches its recorded content hash/),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Nothing to read yet" })).toBeInTheDocument();
    await expectNoAxeViolations(container);

    fake.onStart = () => {
      const run = queuedRun({ id: "r-2" });
      fake.runs = [run, ...fake.runs];
      return { run, status: 202 };
    };
    await userEvent.click(screen.getByRole("button", { name: "Try parsing again" }));
    expect(await (await panel()).findByText("Waiting for the worker")).toBeInTheDocument();
  });

  it.each([
    ["source_unavailable", /could not be read/],
    ["limit_exceeded", /more sections and paragraphs than one parse can hold/],
    ["component_unavailable", /no longer available/],
    ["worker_lost", /worker stopped before it finished/],
    ["internal_error", /Something went wrong while parsing/],
  ] as const)("has a message for the error code %s", async (code, wording) => {
    serve({ runs: [failedRun({ error_code: code })] });
    renderViewer();
    expect(await (await panel()).findByText(wording)).toBeInTheDocument();
  });

  it("still shows the earlier text when a newer parse failed", async () => {
    serve({
      runs: [failedRun({ id: "r-2" }), processingRun({ id: "r-1" })],
      segments: { "r-1": OUTLINE },
    });
    renderViewer();
    expect(await (await panel()).findByText("Parsing failed")).toBeInTheDocument();
    expect(await screen.findByText("First paragraph.")).toBeInTheDocument();
  });
});

describe("VersionViewer: the history of parses", () => {
  const older = processingRun({
    id: "r-1",
    component_version: "1",
    finished_at: "2026-10-12T09:00:00Z",
  });
  const newer = processingRun({
    id: "r-2",
    component_version: "2",
    queued_at: "2026-10-13T09:00:00Z",
    finished_at: "2026-10-13T09:00:02Z",
  });
  const twoParses = () => ({
    runs: [newer, older],
    segments: {
      "r-1": [segment({ id: "o-1", text: "Text from the first parser." })],
      "r-2": [segment({ id: "n-1", text: "Text from the second parser." })],
    },
  });

  it("lists every parse, newest first, and marks the one being read", async () => {
    serve(twoParses());
    renderViewer();
    // Which parse is on screen is known once its text has arrived.
    expect(await screen.findByText("Text from the second parser.")).toBeInTheDocument();
    const history = await screen.findByRole("list", {
      name: "Parses of this version, newest first",
    });
    const entries = within(history).getAllByRole("listitem");
    expect(entries).toHaveLength(2);
    expect(entries[0]).toHaveTextContent("plain_text 2");
    expect(entries[0]).toHaveTextContent("Showing");
    expect(entries[1]).toHaveTextContent("plain_text 1");
    expect(
      within(entries[1] as HTMLElement).getByRole("button", {
        name: /Show the parse with plain_text 1/,
      }),
    ).toBeInTheDocument();
  });

  it("reads an older parse when it is chosen, says it is not the most recent, and can go back", async () => {
    const fake = serve(twoParses());
    renderViewer();
    await screen.findByText("Text from the second parser.");

    await userEvent.click(screen.getByRole("button", { name: /Show the parse with plain_text 1/ }));

    expect(await screen.findByText("Text from the first parser.")).toBeInTheDocument();
    expect(fake.segmentRequests.at(-1)?.get("parse_run_id")).toBe("r-1");
    expect(screen.getByText(/This is not the most recent successful parse/)).toBeInTheDocument();
    expect(screen.getByText(/Parsed with plain_text 1/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Show the parse with plain_text 2/ }));
    expect(await screen.findByText("Text from the second parser.")).toBeInTheDocument();
    expect(screen.queryByText(/not the most recent successful parse/)).not.toBeInTheDocument();
  });

  it("opens the parse named in the address", async () => {
    serve(twoParses());
    renderViewer(`${ROUTE}?parse=r-1`);
    expect(await screen.findByText("Text from the first parser.")).toBeInTheDocument();
  });

  it("explains a named parse that does not exist instead of failing", async () => {
    serve(twoParses());
    renderViewer(`${ROUTE}?parse=nope`);
    expect(
      await screen.findByRole("heading", { name: "That parse was not found" }),
    ).toBeInTheDocument();
  });

  it("shows an error with retry when the history cannot be loaded, and recovers", async () => {
    const fake = serve({ runs: [processingRun()], segments: { "r-1": OUTLINE } });
    server.use(http.get(RUNS, () => new HttpResponse(null, { status: 500 })));
    renderViewer();
    expect(
      await screen.findByText("The history could not be loaded. Try again."),
    ).toBeInTheDocument();

    serve({ runs: fake.runs, segments: fake.segments });
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await (await panel()).findByText("Parsed")).toBeInTheDocument();
  });
});

describe("VersionViewer: the version itself", () => {
  it("explains an unknown version and links back to the document", async () => {
    server.use(
      http.get(BASE, () =>
        HttpResponse.json(problem(404, "document_version_not_found"), { status: 404 }),
      ),
    );
    renderViewer();
    expect(await screen.findByRole("heading", { name: "Version not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to document" })).toHaveAttribute(
      "href",
      "/documents/d-1",
    );
  });

  it("shows an error with retry for any other failure, and recovers", async () => {
    server.use(http.get(BASE, () => new HttpResponse(null, { status: 500 })));
    renderViewer();
    expect(await screen.findByRole("alert")).toHaveTextContent("The version could not be loaded");

    serve();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(
      await screen.findByRole("heading", { level: 1, name: "discharge-summary.txt" }),
    ).toBeInTheDocument();
  });
});

describe("VersionViewer: in Thai", () => {
  it("shows the status, the action, and a failure in Thai", async () => {
    await setLanguage("th");
    serve({ runs: [failedRun({ error_code: "worker_lost" })] });
    renderViewer();
    const status = await panel("การแยกโครงสร้าง");
    expect(await status.findByText("แยกโครงสร้างไม่สำเร็จ")).toBeInTheDocument();
    expect(status.getByText("ตัวประมวลผลหยุดทำงานก่อนที่จะเสร็จ")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "ลองแยกโครงสร้างอีกครั้ง" })).toBeInTheDocument();
  });
});

describe("VersionViewer: opened from a search result", () => {
  beforeEach(() => {
    Element.prototype.scrollIntoView = vi.fn();
  });

  it("marks the segment the link names and moves to it", async () => {
    serve({ runs: [processingRun()], segments: { "r-1": OUTLINE } });
    renderViewer(`${ROUTE}?segment=${encodeURIComponent("s1/s1/p1")}`);

    const target = (await screen.findByText("Review in a month.")).parentElement as HTMLElement;
    await waitFor(() => expect(target).toHaveFocus());
    expect(within(target).getByText("Found by your search")).toBeInTheDocument();
    expect(Element.prototype.scrollIntoView).toHaveBeenCalled();
  });

  it("reads on through the pages of the text until it finds the segment", async () => {
    const fake = serve({ runs: [processingRun()], segments: { "r-1": OUTLINE }, pageSize: 2 });
    renderViewer(`${ROUTE}?segment=${encodeURIComponent("s1/s1/p1")}`);

    const target = (await screen.findByText("Review in a month.")).parentElement as HTMLElement;
    await waitFor(() => expect(target).toHaveFocus());
    // Five segments at two a page: three pages were read, and no more.
    expect(fake.segmentRequests).toHaveLength(3);
    expect(screen.queryByRole("button", { name: /Load more/ })).not.toBeInTheDocument();
  });

  it("stops reading when the segment is not in the text, and marks nothing", async () => {
    const fake = serve({ runs: [processingRun()], segments: { "r-1": OUTLINE }, pageSize: 2 });
    renderViewer(`${ROUTE}?segment=s9%2Fp9`);

    expect(await screen.findByText("Review in a month.")).toBeInTheDocument();
    expect(fake.segmentRequests).toHaveLength(3);
    expect(screen.queryByText("Found by your search")).not.toBeInTheDocument();
  });

  it.each([0, 5, 60, 200])(
    "reads on to the segment whatever the screen is told, and when: %i ms after a change",
    async (delay) => {
      // React Query tells the screen about a change a moment after it happens. When a page comes back
      // inside that moment, the screen never sees "loading the next page" at all, only the new page, so
      // reading on has to follow the pages that have arrived, not a loading state that may never be seen.
      notifyManager.setScheduler((callback) =>
        delay === 0 ? queueMicrotask(callback) : void setTimeout(callback, delay),
      );
      try {
        const fake = serve({ runs: [processingRun()], segments: { "r-1": OUTLINE }, pageSize: 2 });
        renderViewer(`${ROUTE}?segment=${encodeURIComponent("s1/s1/p1")}`);

        const target = (await screen.findByText("Review in a month.", {}, { timeout: 4000 }))
          .parentElement as HTMLElement;
        await waitFor(() => expect(target).toHaveFocus());
        expect(within(target).getByText("Found by your search")).toBeInTheDocument();
        // Each page was asked for once: the first, then after it 2, then after it 4.
        expect(fake.segmentRequests.map((params) => params.get("cursor"))).toEqual([
          null,
          "2",
          "4",
        ]);
      } finally {
        notifyManager.setScheduler(defaultScheduler);
      }
    },
  );

  it("asks once for a page that cannot be loaded, and does not loop on it", async () => {
    serve({ runs: [processingRun()], segments: { "r-1": OUTLINE }, pageSize: 2 });
    const cursors: (string | null)[] = [];
    server.use(
      http.get(`${BASE}/segments`, ({ request }) => {
        const cursor = new URL(request.url).searchParams.get("cursor");
        cursors.push(cursor);
        if (cursor !== null)
          return HttpResponse.json(problem(500, "internal_error"), { status: 500 });
        return HttpResponse.json({
          parse_run: processingRun(),
          items: OUTLINE.slice(0, 2),
          next_cursor: "2",
        });
      }),
    );
    renderViewer(`${ROUTE}?segment=${encodeURIComponent("s1/s1/p1")}`);

    await waitFor(() => expect(cursors).toEqual([null, "2"]));
    // Time enough for a loop to show itself: a request a few milliseconds apart, without end.
    await new Promise((resolve) => setTimeout(resolve, 400));
    expect(cursors).toEqual([null, "2"]);
    expect(screen.queryByText("Found by your search")).not.toBeInTheDocument();
  });

  it("reads only the first page, as before, when no segment is named", async () => {
    const fake = serve({ runs: [processingRun()], segments: { "r-1": OUTLINE }, pageSize: 2 });
    renderViewer();
    expect(await screen.findByText("First paragraph.")).toBeInTheDocument();
    await new Promise((resolve) => setTimeout(resolve, 80));
    expect(fake.segmentRequests).toHaveLength(1);
  });
});
