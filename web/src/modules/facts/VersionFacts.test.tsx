import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { Route, Routes } from "react-router";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import {
  apiPath,
  document as documentFixture,
  extractionRun,
  fact,
  medicationFact,
  observationFact,
  page,
  problem,
  queuedRun,
} from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { VersionFacts } from "./VersionFacts";

// Polling is fast in tests, so a change in the fake server shows up within a few milliseconds.
vi.mock("./polling", () => ({ EXTRACTION_POLL_INTERVAL_MS: 20 }));

type Run = ReturnType<typeof extractionRun>;
type Fact =
  | ReturnType<typeof fact>
  | ReturnType<typeof observationFact>
  | ReturnType<typeof medicationFact>;

const BASE = apiPath("/api/v1/documents/d-1/versions/v-1");
const RUNS = apiPath("/api/v1/processing-runs");

interface FakeServer {
  /** Newest first, as the API lists them. */
  runs: Run[];
  facts: Fact[];
  subjectState: "assigned" | "unassigned";
  pageSize: number;
  startRequests: number;
  runRequests: URLSearchParams[];
  factRequests: URLSearchParams[];
  /** What a "start extraction" request answers with. */
  onStart: () => { run: Run; status: number } | Response;
}

/** A fake of the endpoints the section talks to, behaving like the real ones. */
function serve(initial: Partial<FakeServer> = {}): FakeServer {
  const state: FakeServer = {
    runs: [],
    facts: [],
    subjectState: "assigned",
    pageSize: 100,
    startRequests: 0,
    runRequests: [],
    factRequests: [],
    onStart: () => {
      throw new Error("this test did not expect an extraction to be started");
    },
    ...initial,
  };
  server.use(
    http.get(apiPath("/api/v1/documents/d-1"), () =>
      HttpResponse.json(
        documentFixture({
          subject_state: state.subjectState,
          subject_id: state.subjectState === "assigned" ? "s-1" : null,
          subject_display_label: state.subjectState === "assigned" ? "SYN-0001" : null,
        }),
      ),
    ),
    http.get(RUNS, ({ request }) => {
      state.runRequests.push(new URL(request.url).searchParams);
      return HttpResponse.json(page(state.runs));
    }),
    http.post(`${BASE}/extract`, () => {
      state.startRequests += 1;
      const answer = state.onStart();
      return answer instanceof Response ? answer : HttpResponse.json(answer.run, answer);
    }),
    http.get(`${BASE}/facts`, ({ request }) => {
      const params = new URL(request.url).searchParams;
      state.factRequests.push(params);
      const wanted = params.get("fact_type");
      // Like the API: a rejected fact is left out unless it is asked for.
      const includeRejected = params.get("include_rejected") === "true";
      const matching = state.facts.filter(
        (f) =>
          (wanted === null || f.fact_type === wanted) &&
          (includeRejected || f.verification_state !== "rejected"),
      );
      const offset = Number(params.get("cursor") ?? 0);
      const items = matching.slice(offset, offset + state.pageSize);
      const next = offset + items.length;
      return HttpResponse.json(page(items, next < matching.length ? String(next) : null));
    }),
  );
  return state;
}

function renderFacts(parsed = true) {
  return renderWithProviders(
    <Routes>
      <Route
        path="/documents/:documentId/versions/:versionId"
        element={<VersionFacts documentId="d-1" versionId="v-1" parsed={parsed} />}
      />
    </Routes>,
    "/documents/d-1/versions/v-1",
  );
}

const DIABETES = fact();
const CHEST_PAIN = fact({
  id: "f-2",
  condition_text: "chest pain",
  polarity: "negated",
  evidence: [
    {
      ...fact().evidence[0],
      id: "e-2",
      quote: "no chest pain",
      start_offset: 45,
      end_offset: 58,
    } as ReturnType<typeof fact>["evidence"][number],
  ],
});

/** The extraction panel. */
async function panel() {
  return within(await screen.findByRole("region", { name: "Extraction" }));
}

describe("VersionFacts: before anything is extracted", () => {
  it("says it was not extracted, offers to extract, and shows an empty list that says what to do", async () => {
    const fake = serve();
    const { container } = renderFacts();

    expect(await (await panel()).findByText("Not extracted yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Extract facts" })).toBeEnabled();
    expect(await screen.findByRole("heading", { name: "No facts yet" })).toBeInTheDocument();
    expect(fake.runRequests[0]?.get("stage")).toBe("extract");
    expect(fake.runRequests[0]?.get("document_version_id")).toBe("v-1");
    await expectNoAxeViolations(container);
  });

  it("says results start as unverified suggestions, that only a person decides, and that nothing is advice", async () => {
    serve();
    renderFacts();
    const intro = await screen.findByText(/Each result starts as an unverified suggestion/);
    expect(intro).toHaveTextContent(
      "Only a person can verify, correct, or reject one, on the Review page; MedAtlas never does.",
    );
    expect(intro).toHaveTextContent("Nothing here is advice.");
    expect(
      screen.getByText(/says whether a person has verified, corrected, or rejected it/),
    ).toBeInTheDocument();
  });

  it("does not say nothing is confirmed above a list that can hold a verified fact", async () => {
    // The extraction panel is on the same page as the facts, which may already be decided.
    serve({
      runs: [extractionRun()],
      facts: [
        DIABETES,
        fact({ id: "f-9", condition_text: "gout", verification_state: "verified" }),
      ],
    });
    renderFacts();
    expect(await screen.findByText("Verified")).toBeInTheDocument();
    expect(screen.queryByText(/Nothing here is confirmed/)).not.toBeInTheDocument();
    expect(screen.queryByText(/nothing is confirmed/i)).not.toBeInTheDocument();
  });

  it("cannot extract a version that is not parsed, and says to parse it first", async () => {
    serve();
    renderFacts(false);
    expect(
      await screen.findByText("Parse this version first. Extraction reads the parsed text."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Extract facts" })).toBeDisabled();
  });

  it("cannot extract a document with no subject, and links to where one is assigned", async () => {
    serve({ subjectState: "unassigned" });
    renderFacts();
    expect(await screen.findByText(/Assign this document to a subject first/)).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Go to the document to assign a subject" }),
    ).toHaveAttribute("href", "/documents/d-1");
    expect(screen.getByRole("button", { name: "Extract facts" })).toBeDisabled();
  });
});

describe("VersionFacts: starting an extraction and following it", () => {
  it("queues the run, shows that it waits for the worker, and follows it to the conditions", async () => {
    const fake = serve();
    fake.onStart = () => {
      const run = queuedRun({ id: "x-1", stage: "extract", provider: "replay", model: "m" });
      fake.runs = [run];
      return { run, status: 202 };
    };
    renderFacts();

    await userEvent.click(await screen.findByRole("button", { name: "Extract facts" }));
    expect(await (await panel()).findByText("Waiting for the worker")).toBeInTheDocument();
    expect(fake.startRequests).toBe(1);
    expect(screen.queryByRole("button", { name: /Extract/ })).not.toBeInTheDocument();
    expect(
      screen.getByText("The facts will appear here when extraction has finished."),
    ).toBeInTheDocument();

    fake.runs = [extractionRun({ status: "running", finished_at: null })];
    expect(await (await panel()).findByText("Extracting…")).toBeInTheDocument();

    fake.runs = [extractionRun()];
    fake.facts = [DIABETES, CHEST_PAIN];
    expect(await (await panel()).findByText("Extracted")).toBeInTheDocument();
    const list = await screen.findByRole("list", {
      name: "Facts found in this version, in the order they were extracted",
    });
    expect(list.querySelectorAll(":scope > li")).toHaveLength(2);
    expect(within(list).getByText("chest pain", { selector: "p" })).toBeInTheDocument();

    // Once nothing is unfinished it stops polling.
    await new Promise((resolve) => setTimeout(resolve, 100));
    const asked = fake.runRequests.length;
    await new Promise((resolve) => setTimeout(resolve, 100));
    expect(fake.runRequests.length).toBe(asked);
  });

  it("reports what the finished run did in counts, and what rejected means", async () => {
    serve({ runs: [extractionRun()], facts: [DIABETES] });
    renderFacts();
    const status = await panel();
    expect(await status.findByText("Extracted")).toBeInTheDocument();
    expect(status.getByText("Accepted").nextElementSibling).toHaveTextContent("2");
    expect(status.getByText("Already known").nextElementSibling).toHaveTextContent("0");
    expect(status.getByText("Rejected").nextElementSibling).toHaveTextContent("1");
    expect(status.getByText(/They were not saved/)).toBeInTheDocument();
    expect(status.getByText("replay · recorded-model-1")).toBeInTheDocument();
  });

  it("says plainly when the run used recorded answers and not a live model", async () => {
    serve({ runs: [extractionRun({ provider: "replay" })] });
    renderFacts();
    expect(
      await screen.findByText("This run used recorded sample answers, not a live model."),
    ).toBeInTheDocument();
  });

  it("does not say that for a live provider", async () => {
    serve({ runs: [extractionRun({ provider: "anthropic", model: "claude-opus-5-5" })] });
    renderFacts();
    expect(await screen.findByText("anthropic · claude-opus-5-5")).toBeInTheDocument();
    expect(screen.queryByText(/recorded sample answers/)).not.toBeInTheDocument();
  });

  it("shows no rejected explanation when nothing was rejected", async () => {
    serve({ runs: [extractionRun({ proposals_rejected: 0 })] });
    renderFacts();
    expect(await screen.findByText("Extracted")).toBeInTheDocument();
    expect(screen.queryByText(/They were not saved/)).not.toBeInTheDocument();
  });

  it("explains it, instead of starting a second run, when the version is already extracted", async () => {
    const done = extractionRun();
    const fake = serve({ runs: [done] });
    fake.onStart = () => ({ run: done, status: 200 });
    renderFacts();
    await userEvent.click(await screen.findByRole("button", { name: "Extract again" }));
    expect(
      await screen.findByText(
        "This version has already been extracted with this model. Nothing changed.",
      ),
    ).toBeInTheDocument();
  });

  it("shows attempt 2 while a retry waits after a failure", async () => {
    serve({
      runs: [
        queuedRun({ id: "x-2", stage: "extract", attempt: 2, retry_of_run_id: "x-1" }),
        extractionRun({ id: "x-1", status: "failed", error_code: "provider_unavailable" }),
      ],
    });
    renderFacts();
    const status = await panel();
    expect(await status.findByText("Waiting for the worker")).toBeInTheDocument();
    expect(status.getByText("Attempt 2")).toBeInTheDocument();
  });
});

describe("VersionFacts: when it fails", () => {
  it.each([
    ["source_unavailable", /could not be read for extraction, or it no longer has a subject/],
    ["limit_exceeded", /too large to extract in one run/],
    ["component_unavailable", /not the one the worker has now/],
    ["worker_lost", /worker stopped before it finished/],
    ["internal_error", /Something went wrong during extraction/],
    ["provider_unavailable", /model service could not be used/],
    ["no_recorded_response", /recorded sample answers have none for this document/],
    ["model_refused", /model declined to answer/],
    ["model_output_invalid", /model's answer could not be used/],
  ] as const)(
    "says why in the app's own words for %s, and offers to try again",
    async (code, words) => {
      serve({ runs: [extractionRun({ status: "failed", error_code: code })] });
      renderFacts();
      const status = await panel();
      expect(await status.findByText("Extraction failed")).toBeInTheDocument();
      expect(status.getByText(words)).toBeInTheDocument();
      expect(status.queryByText(code)).not.toBeInTheDocument(); // the code itself is never shown
      expect(screen.getByRole("button", { name: "Try extracting again" })).toBeEnabled();
    },
  );

  it.each([
    [
      409,
      "subject_required",
      "Assign this document to a subject first. Every fact belongs to a subject.",
    ],
    [409, "parse_required", "Parse this version first. Extraction reads the parsed text."],
    [503, "provider_not_configured", "No AI model is configured, so extraction is not available."],
    [404, "document_version_not_found", "That version no longer exists."],
  ])("shows the app's own wording when the API refuses with %s %s", async (status, code, words) => {
    serve();
    server.use(
      http.post(`${BASE}/extract`, () => HttpResponse.json(problem(status, code), { status })),
    );
    renderFacts();
    await userEvent.click(await screen.findByRole("button", { name: "Extract facts" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(words);
    expect(alert).not.toHaveTextContent("Server wording");
    expect(screen.getByRole("button", { name: "Extract facts" })).toBeEnabled();
  });

  it("shows an error with a retry when the extractions cannot be loaded, and recovers", async () => {
    serve();
    let fail = true;
    server.use(
      http.get(RUNS, () =>
        fail
          ? HttpResponse.json(problem(500, "internal_error"), { status: 500 })
          : HttpResponse.json(page([])),
      ),
    );
    renderFacts();
    expect(
      await screen.findByText("The extractions could not be loaded. Try again."),
    ).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Not extracted yet")).toBeInTheDocument();
  });
});

describe("VersionFacts: the conditions", () => {
  it("shows every condition with its origin, verification, certainty, and quote", async () => {
    serve({
      runs: [extractionRun()],
      facts: [DIABETES, fact({ id: "f-3", condition_text: "gout", certainty: "hedged" })],
    });
    const { container } = renderFacts();
    const list = await screen.findByRole("list", { name: /Facts found in this version/ });
    expect(within(list).getAllByText("AI-extracted")).toHaveLength(2);
    expect(within(list).getAllByText("Unverified")).toHaveLength(2);
    expect(within(list).getByText("Stated")).toBeInTheDocument();
    expect(within(list).getByText("Hedged")).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("shows the source passage with the cited words marked when asked", async () => {
    serve({ runs: [extractionRun()], facts: [DIABETES] });
    const { container } = renderFacts();
    await userEvent.click(await screen.findByText("View source"));
    expect(container.querySelector("mark")).toHaveTextContent("type 2 diabetes mellitus");
    expect(screen.getByText("Location p1")).toBeInTheDocument();
  });

  it("says nothing was found, and not that nothing was tried, after a run with no conditions", async () => {
    serve({ runs: [extractionRun({ proposals_accepted: 0, proposals_rejected: 0 })], facts: [] });
    renderFacts();
    expect(await screen.findByRole("heading", { name: "No facts found" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "No facts yet" })).not.toBeInTheDocument();
  });

  it("shows the earlier conditions and says a new extraction is running", async () => {
    serve({
      runs: [extractionRun({ id: "x-2", status: "running", finished_at: null }), extractionRun()],
      facts: [DIABETES],
    });
    renderFacts();
    expect(
      await screen.findByText("A new extraction is running. This list updates when it finishes."),
    ).toBeInTheDocument();
    expect(screen.getByText("type 2 diabetes mellitus", { selector: "p" })).toBeInTheDocument();
  });

  it("shows a loading state while the conditions arrive", async () => {
    serve({ runs: [extractionRun()] });
    server.use(http.get(`${BASE}/facts`, () => new Promise(() => {})));
    renderFacts();
    expect(await screen.findByText("Loading facts…")).toBeInTheDocument();
  });

  it("shows an error with a retry when the conditions cannot be loaded, and recovers", async () => {
    serve({ runs: [extractionRun()], facts: [DIABETES] });
    let fail = true;
    server.use(
      http.get(`${BASE}/facts`, () =>
        fail
          ? HttpResponse.json(problem(500, "internal_error"), { status: 500 })
          : HttpResponse.json(page([DIABETES])),
      ),
    );
    renderFacts();
    expect(
      await screen.findByText("The facts could not be loaded. Try again."),
    ).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(
      await screen.findByText("type 2 diabetes mellitus", { selector: "p" }),
    ).toBeInTheDocument();
  });

  it("loads more conditions a page at a time", async () => {
    const many = Array.from({ length: 5 }, (_, i) =>
      fact({ id: `f-${i}`, condition_text: `condition ${i}` }),
    );
    const fake = serve({ runs: [extractionRun()], facts: many, pageSize: 2 });
    renderFacts();
    expect(await screen.findByText("condition 0", { selector: "p" })).toBeInTheDocument();
    expect(screen.queryByText("condition 2", { selector: "p" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(await screen.findByText("condition 2", { selector: "p" })).toBeInTheDocument();
    expect(fake.factRequests.map((p) => p.get("cursor"))).toEqual([null, "2"]);
    await userEvent.click(screen.getByRole("button", { name: "Load more" }));
    await waitFor(() =>
      expect(screen.getByText("condition 4", { selector: "p" })).toBeInTheDocument(),
    );
    expect(screen.queryByRole("button", { name: "Load more" })).not.toBeInTheDocument();
  });

  it("leaves out a fact a reviewer rejected, and brings it back when asked", async () => {
    const REJECTED = fact({ id: "f-9", condition_text: "gout", verification_state: "rejected" });
    const fake = serve({ runs: [extractionRun()], facts: [DIABETES, REJECTED] });
    renderFacts();
    await screen.findByText("type 2 diabetes mellitus", { selector: "p" });
    expect(screen.queryByText("gout", { selector: "p" })).not.toBeInTheDocument();
    // The parameter is only sent when it is set.
    expect(fake.factRequests.at(-1)?.has("include_rejected")).toBe(false);

    const toggle = screen.getByRole("checkbox", { name: "Include rejected facts" });
    expect(toggle).not.toBeChecked();
    await userEvent.click(toggle);
    const gout = await screen.findByText("gout", { selector: "p" });
    expect(fake.factRequests.at(-1)?.get("include_rejected")).toBe("true");
    // It is shown as rejected, not as a fact in good standing.
    expect(gout.closest("li")).toHaveTextContent("Rejected");

    await userEvent.click(toggle);
    await waitFor(() =>
      expect(screen.queryByText("gout", { selector: "p" })).not.toBeInTheDocument(),
    );
  });

  it("shows what a person did with each fact, and links each to where it is reviewed", async () => {
    serve({
      runs: [extractionRun()],
      facts: [
        DIABETES,
        fact({ id: "f-6", condition_text: "asthma", verification_state: "verified" }),
        fact({
          id: "f-7",
          condition_text: "gout",
          verification_state: "corrected",
          revision_number: 2,
        }),
      ],
    });
    renderFacts();
    const list = await screen.findByRole("list", { name: /Facts found in this version/ });
    expect(within(list).getAllByText("AI-extracted")).toHaveLength(3);
    expect(within(list).getByText("Verified")).toBeInTheDocument();
    expect(within(list).getByText("Corrected")).toBeInTheDocument();
    expect(within(list).getByText("Unverified")).toBeInTheDocument();
    expect(
      within(list).getByText(
        /A reviewer corrected this fact\. What it said when the model found it/,
      ),
    ).toBeInTheDocument();

    const links = within(list).getAllByRole("link", { name: "Review this fact" });
    expect(links.map((link) => link.getAttribute("href"))).toEqual([
      "/review?fact=f-1&state=unverified",
      "/review?fact=f-6&state=verified",
      "/review?fact=f-7&state=corrected",
    ]);
  });

  it("offers nothing that could verify, correct, or reject a condition", async () => {
    serve({ runs: [extractionRun()], facts: [DIABETES] });
    renderFacts();
    await screen.findByText("type 2 diabetes mellitus", { selector: "p" });
    expect(
      screen.queryByRole("button", { name: /verify|confirm|correct|reject|accept/i }),
    ).not.toBeInTheDocument();
  });
});

describe("VersionFacts: observations, medication statements, and their time", () => {
  const HAEMOGLOBIN = observationFact();
  const METFORMIN = medicationFact();

  it("lists conditions, observations, and medication statements together, each as what it is", async () => {
    serve({ runs: [extractionRun()], facts: [DIABETES, HAEMOGLOBIN, METFORMIN] });
    const { container } = renderFacts();
    const list = await screen.findByRole("list", { name: /Facts found in this version/ });
    expect(list.querySelectorAll(":scope > li")).toHaveLength(3);
    expect(within(list).getByText("Condition")).toBeInTheDocument();
    expect(within(list).getByText("Observation")).toBeInTheDocument();
    expect(within(list).getByText("Medication statement")).toBeInTheDocument();
    expect(within(list).getByText("Haemoglobin", { selector: "p" })).toBeInTheDocument();
    expect(within(list).getByText("Metformin", { selector: "p" })).toBeInTheDocument();
    // Every fact, whatever its kind, shows all three labels.
    expect(within(list).getAllByText("AI-extracted")).toHaveLength(3);
    expect(within(list).getAllByText("Unverified")).toHaveLength(3);
    await expectNoAxeViolations(container);
  });

  it("says every medication statement is not an order", async () => {
    serve({ runs: [extractionRun()], facts: [METFORMIN] });
    renderFacts();
    expect(await screen.findByText("Not an order.")).toBeInTheDocument();
    expect(
      screen.getByText(/does not order, recommend, or check any medicine or dose/),
    ).toBeInTheDocument();
    expect(screen.getByText("Taking, from the words “resumed”")).toBeInTheDocument();
  });

  it("shows the time of an observation to the precision it has, with the words it came from", async () => {
    serve({ runs: [extractionRun()], facts: [HAEMOGLOBIN] });
    renderFacts();
    expect(await screen.findByText(/Mar 4, 2024/)).toBeInTheDocument();
    expect(
      screen.getByText("Date words, as the model gave them: “2024-03-04”"),
    ).toBeInTheDocument();
  });

  it("offers no way to verify, correct, reject, or act on an observation or a medication statement", async () => {
    serve({ runs: [extractionRun()], facts: [HAEMOGLOBIN, METFORMIN] });
    renderFacts();
    await screen.findByText("Haemoglobin", { selector: "p" });
    expect(
      screen.queryByRole("button", {
        name: /verify|confirm|correct|reject|accept|order|prescribe|dose|convert/i,
      }),
    ).not.toBeInTheDocument();
  });

  describe("limiting the list to one kind", () => {
    const ALL = [DIABETES, HAEMOGLOBIN, METFORMIN];

    it("asks the server for that kind, marks the choice, and shows only those facts", async () => {
      const fake = serve({ runs: [extractionRun()], facts: ALL });
      renderFacts();
      const filter = await screen.findByRole("group", { name: "Show" });
      expect(within(filter).getByRole("button", { name: "All" })).toHaveAttribute(
        "aria-pressed",
        "true",
      );

      await userEvent.click(within(filter).getByRole("button", { name: "Observations" }));
      expect(await screen.findByText("Haemoglobin", { selector: "p" })).toBeInTheDocument();
      await waitFor(() =>
        expect(screen.queryByText("Metformin", { selector: "p" })).not.toBeInTheDocument(),
      );
      expect(fake.factRequests.at(-1)?.get("fact_type")).toBe("observation");
      expect(within(filter).getByRole("button", { name: "Observations" })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
      expect(within(filter).getByRole("button", { name: "All" })).toHaveAttribute(
        "aria-pressed",
        "false",
      );

      await userEvent.click(within(filter).getByRole("button", { name: "All" }));
      expect(await screen.findByText("Metformin", { selector: "p" })).toBeInTheDocument();
      expect(fake.factRequests.at(-1)?.get("fact_type")).toBeNull();
    });

    it("says none of that kind were found, without claiming nothing was found at all", async () => {
      serve({ runs: [extractionRun()], facts: [DIABETES] });
      renderFacts();
      await userEvent.click(await screen.findByRole("button", { name: "Medication statements" }));
      expect(await screen.findByRole("heading", { name: "None of this kind" })).toBeInTheDocument();
      expect(screen.queryByRole("heading", { name: "No facts found" })).not.toBeInTheDocument();
      // The filter stays, so the person can go back.
      expect(screen.getByRole("button", { name: "All" })).toBeInTheDocument();
    });

    it("pages within the chosen kind", async () => {
      const many = Array.from({ length: 3 }, (_, i) =>
        observationFact({ id: `o-${i}`, name: `Analyte ${i}` }),
      );
      const fake = serve({
        runs: [extractionRun()],
        facts: [DIABETES, ...many, METFORMIN],
        pageSize: 2,
      });
      renderFacts();
      await userEvent.click(await screen.findByRole("button", { name: "Observations" }));
      expect(await screen.findByText("Analyte 0", { selector: "p" })).toBeInTheDocument();
      await userEvent.click(screen.getByRole("button", { name: "Load more" }));
      expect(await screen.findByText("Analyte 2", { selector: "p" })).toBeInTheDocument();
      const asked = fake.factRequests.filter((p) => p.get("fact_type") === "observation");
      expect(asked.map((p) => p.get("cursor"))).toEqual([null, "2"]);
    });

    it("is not offered before anything has been extracted", async () => {
      serve();
      renderFacts();
      await screen.findByRole("heading", { name: "No facts yet" });
      expect(screen.queryByRole("group", { name: "Show" })).not.toBeInTheDocument();
    });
  });
});

describe("VersionFacts: in Thai", () => {
  it("shows the panel and the conditions in Thai", async () => {
    await setLanguage("th");
    serve({ runs: [extractionRun()], facts: [DIABETES, observationFact(), medicationFact()] });
    const { container } = renderFacts();
    expect(await screen.findByRole("heading", { name: "การสกัดข้อมูล" })).toBeInTheDocument();
    expect(await screen.findByText("สกัดข้อมูลแล้ว")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "ข้อเท็จจริงที่พบ" })).toBeInTheDocument();
    expect(await screen.findAllByText("ยังไม่ได้ตรวจสอบ")).toHaveLength(3);
    expect(screen.getByText("ไม่ใช่คำสั่งใช้ยา.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "สกัดข้อมูลอีกครั้ง" })).toBeInTheDocument();
    // The panel names the Review page by the same word as the menu, and does not say nothing is confirmed.
    expect(screen.getByText(/ในหน้า “ตรวจทาน”/)).toBeInTheDocument();
    expect(screen.queryByText(/ไม่มีสิ่งใดที่นี่ได้รับการยืนยัน/)).not.toBeInTheDocument();
    await expectNoAxeViolations(container);
  });
});
