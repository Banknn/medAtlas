import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { Route, Routes } from "react-router";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import {
  apiPath,
  concept,
  failedRun,
  mapping,
  normalizationRun,
  page,
  problem,
  queuedRun,
} from "@/core/test/fixtures";
import { nth } from "@/core/test/nth";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { VersionMappings } from "./VersionMappings";

// Polling is fast in tests, so a change in the fake server shows up within a few milliseconds.
vi.mock("./polling", () => ({ NORMALIZATION_POLL_INTERVAL_MS: 20 }));

type Run = ReturnType<typeof normalizationRun>;
type Mapping = ReturnType<typeof mapping>;

const BASE = apiPath("/api/v1/documents/d-1/versions/v-1");
const RUNS = apiPath("/api/v1/processing-runs");

interface FakeServer {
  /** Newest first, as the API lists them. */
  runs: Run[];
  mappings: Mapping[];
  pageSize: number;
  startRequests: number;
  runRequests: URLSearchParams[];
  mappingRequests: URLSearchParams[];
  /** What a "start normalization" request answers with. */
  onStart: () => { run: Run; status: number } | Response;
}

/** A fake of the endpoints the section talks to, behaving like the real ones. */
function serve(initial: Partial<FakeServer> = {}): FakeServer {
  const state: FakeServer = {
    runs: [],
    mappings: [],
    pageSize: 100,
    startRequests: 0,
    runRequests: [],
    mappingRequests: [],
    onStart: () => {
      throw new Error("this test did not expect a normalization to be started");
    },
    ...initial,
  };
  server.use(
    http.get(RUNS, ({ request }) => {
      state.runRequests.push(new URL(request.url).searchParams);
      return HttpResponse.json(page(state.runs));
    }),
    http.post(`${BASE}/normalize`, () => {
      state.startRequests += 1;
      const answer = state.onStart();
      return answer instanceof Response ? answer : HttpResponse.json(answer.run, answer);
    }),
    http.get(`${BASE}/mappings`, ({ request }) => {
      const params = new URL(request.url).searchParams;
      state.mappingRequests.push(params);
      // Like the API: a rejected mapping is left out unless it is asked for.
      const includeRejected = params.get("include_rejected") === "true";
      const matching = state.mappings.filter(
        (m) => includeRejected || m.verification_state !== "rejected",
      );
      const offset = Number(params.get("cursor") ?? 0);
      const items = matching.slice(offset, offset + state.pageSize);
      const next = offset + items.length;
      return HttpResponse.json(page(items, next < matching.length ? String(next) : null));
    }),
  );
  return state;
}

function renderMappings() {
  return renderWithProviders(
    <Routes>
      <Route
        path="/documents/:documentId/versions/:versionId"
        element={<VersionMappings documentId="d-1" versionId="v-1" />}
      />
    </Routes>,
    "/documents/d-1/versions/v-1",
  );
}

/** The matching panel. */
async function panel() {
  return within(await screen.findByRole("region", { name: "Matching terms to concepts" }));
}

const DIABETES = mapping();
const SOB = mapping({
  id: "m-2",
  fact_id: "f-2",
  source_text: "SOB",
  method: "ai_suggested",
  concept: concept({ id: "c-2", code: "COND-DYSPNOEA", display: "Shortness of breath" }),
});
const UNIT = mapping({
  id: "m-3",
  fact_id: "f-3",
  fact_type: "observation",
  field: "observation_unit",
  source_text: "mg/dL",
  concept: concept({
    id: "c-3",
    code: "mg/dL",
    display: "milligram per decilitre",
    domain: "unit",
    system: {
      code: "ucum",
      version: "2.2-s1",
      name: "Unified Code for Units of Measure (UCUM), a subset of common units",
      kind: "external_subset",
    },
  }),
  quantity: { value: "0.9", unit: "g/L", source_value: "90", source_unit: "mg/dL" },
});

describe("VersionMappings: before anything is matched", () => {
  it("says it was not matched, offers to match, and shows an empty list that says what to do", async () => {
    const fake = serve();
    const { container } = renderMappings();

    expect(await (await panel()).findByText("Not matched yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Match terms" })).toBeEnabled();
    expect(await screen.findByText("Nothing matched yet")).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Mappings of this version" })).toBeNull();
    expect(fake.runRequests[0]?.get("stage")).toBe("normalize");
    await expectNoAxeViolations(container);
  });

  it("shows a loading state, then an error with a way to retry, when the runs cannot be read", async () => {
    server.use(
      http.get(RUNS, () => HttpResponse.json(problem(500, "internal_error"), { status: 500 })),
    );
    renderMappings();
    expect(
      await screen.findByText("The matching status could not be loaded. Try again."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});

describe("VersionMappings: asking for a matching", () => {
  it("queues a run, says it is waiting, and shows the mappings when the worker is done", async () => {
    const run = queuedRun({ id: "n-1", stage: "normalize", component_name: "normalize_terms" });
    const fake: FakeServer = serve({
      onStart: () => {
        fake.runs = [run]; // the run now exists, waiting for the worker
        return { run, status: 202 };
      },
    });
    renderMappings();
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Match terms" }));
    expect(fake.startRequests).toBe(1);

    // The worker takes the run, finishes it, and the mappings exist: the screen follows by polling.
    fake.runs = [
      normalizationRun({
        status: "running",
        finished_at: null,
        proposals_accepted: null,
        proposals_corroborated: null,
        proposals_rejected: null,
      }),
    ];
    expect(await (await panel()).findByText("Matching…")).toBeInTheDocument();
    fake.mappings = [DIABETES];
    fake.runs = [normalizationRun()];
    expect(await (await panel()).findByText("Matched")).toBeInTheDocument();
    expect(await screen.findByText("type 2 diabetes mellitus")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Match again" })).toBeEnabled();
  });

  it("says why when the terminology is not loaded", async () => {
    serve({
      onStart: () => HttpResponse.json(problem(409, "terminology_not_loaded"), { status: 409 }),
    });
    renderMappings();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Match terms" }));
    expect(
      await screen.findByText(/No terminology is loaded yet, so there is nothing to match to/),
    ).toBeInTheDocument();
  });

  it("says nothing changed when the same matching has already been done", async () => {
    const done = normalizationRun();
    serve({ runs: [done], onStart: () => ({ run: done, status: 200 }) });
    renderMappings();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Match again" }));
    expect(
      await screen.findByText(
        "This version has already been matched with this model. Nothing changed.",
      ),
    ).toBeInTheDocument();
  });

  it("explains a failure in the app's own words, by the run's error code, and offers to try again", async () => {
    serve({ runs: [failedRun({ stage: "normalize", error_code: "limit_exceeded" })] });
    renderMappings();
    expect(await screen.findByText("Matching failed")).toBeInTheDocument();
    expect(
      screen.getByText(
        "There are too many concepts to show a model at once, so nothing was matched.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try matching again" })).toBeEnabled();
  });

  it("says a run that was overtaken by a change named everything that can change, not only the model", async () => {
    // The worker refuses to run under a label that is no longer true: another model or prompt, more
    // terminology loaded, or a fact corrected, rejected, or reopened after the request (ADR-0020).
    serve({ runs: [failedRun({ stage: "normalize", error_code: "component_unavailable" })] });
    renderMappings();
    expect(await screen.findByText("Matching failed")).toBeInTheDocument();
    expect(
      screen.getByText(
        "The model, prompt, terminology, or facts have changed since this run was queued, so nothing was matched.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/not the one the worker has now/)).not.toBeInTheDocument();
    expect(screen.queryByText("component_unavailable")).not.toBeInTheDocument(); // the code is never shown
    expect(screen.getByRole("button", { name: "Try matching again" })).toBeEnabled();
  });

  it("says the same in Thai, naming the four things that can change", async () => {
    serve({ runs: [failedRun({ stage: "normalize", error_code: "component_unavailable" })] });
    await setLanguage("th");
    renderMappings();
    const message = await screen.findByText(/เปลี่ยนไปในระหว่างที่งานนี้รออยู่/);
    for (const named of ["โมเดล", "พรอมต์", "คลังศัพท์", "ข้อเท็จจริง"]) {
      expect(message.textContent).toContain(named);
    }
    expect(message.textContent).toContain("จึงไม่ได้จับคู่");
  });

  it("reports what the finished run did as counts, and says what a discarded suggestion is", async () => {
    serve({
      runs: [
        normalizationRun({
          proposals_accepted: 4,
          proposals_corroborated: 1,
          proposals_rejected: 2,
        }),
      ],
      mappings: [DIABETES],
    });
    renderMappings();
    const inPanel = await panel();
    expect(await inPanel.findByText("Matched")).toBeInTheDocument();
    expect(inPanel.getByText("Already mapped")).toBeInTheDocument();
    expect(inPanel.getByText("Discarded")).toBeInTheDocument();
    expect(inPanel.getByText(/not in the list the model was shown/)).toBeInTheDocument();
    expect(
      inPanel.getByText("This run used recorded sample answers, not a live model."),
    ).toBeInTheDocument();
  });
});

describe("VersionMappings: the mappings", () => {
  it("shows each wording beside the concept it was matched to, how, and whether anyone has checked", async () => {
    serve({ runs: [normalizationRun()], mappings: [DIABETES, SOB, UNIT] });
    const { container } = renderMappings();

    const list = await screen.findByRole("list", { name: "Mappings of this version" });
    const rows = within(list).getAllByRole("listitem");
    const [first, second, third] = [nth(rows, 0), nth(rows, 1), nth(rows, 2)];

    expect(within(first).getByText("type 2 diabetes mellitus")).toBeInTheDocument(); // the fact's own words
    expect(within(first).getByText("Type 2 diabetes mellitus")).toBeInTheDocument(); // the concept's name
    expect(within(first).getByText("COND-T2DM")).toBeInTheDocument();
    expect(within(first).getByText("medatlas-sample version 1")).toBeInTheDocument();
    expect(within(first).getByText("Local sample, not a standard")).toBeInTheDocument();
    expect(within(first).getByText("Same words as the concept")).toBeInTheDocument();
    expect(within(first).getByText("Unverified")).toBeInTheDocument();
    expect(within(first).getByRole("link", { name: "Review this mapping" })).toHaveAttribute(
      "href",
      "/terminology/review?mapping=m-1&state=unverified",
    );

    expect(within(second).getByText("Suggested by AI")).toBeInTheDocument();
    expect(within(second).getByText("Shortness of breath")).toBeInTheDocument();

    expect(within(third).getByText("Subset of an external standard")).toBeInTheDocument();
    // The stated number and its unit are shown beside the converted one, so neither is read alone.
    expect(within(third).getByText(/Computed: 90 mg\/dL = 0\.9 g\/L\./)).toBeInTheDocument();
    expect(within(third).getByText(/stated number and unit stay as written/)).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("names the wording by kind: condition, measurement, unit, medicine", async () => {
    serve({ runs: [normalizationRun()], mappings: [DIABETES, UNIT] });
    renderMappings();
    const list = await screen.findByRole("list", { name: "Mappings of this version" });
    expect(within(list).getByText("Condition")).toBeInTheDocument();
    expect(within(list).getByText("Unit")).toBeInTheDocument();
  });

  it("says when a mapping is for the corrected, current revision of the fact", async () => {
    serve({
      runs: [normalizationRun()],
      mappings: [mapping({ revision_number: 2, current_revision_number: 2 })],
    });
    renderMappings();
    expect(
      await screen.findByText("For revision 2 of the fact, as a reviewer corrected it."),
    ).toBeInTheDocument();
    expect(screen.queryByText("Earlier revision")).toBeNull();
  });

  it("marks a mapping of an earlier revision apart from the one of the revision the fact has now", async () => {
    const earlier = mapping({
      id: "m-old",
      source_text: "SOB",
      revision_number: 1,
      current_revision_number: 2,
    });
    const current = mapping({
      id: "m-new",
      source_text: "dyspnoea",
      revision_number: 2,
      current_revision_number: 2,
    });
    serve({ runs: [normalizationRun()], mappings: [earlier, current] });
    const { container } = renderMappings();
    const list = await screen.findByRole("list", { name: "Mappings of this version" });
    const [oldItem, newItem] = within(list).getAllByRole("listitem");

    expect(within(oldItem as HTMLElement).getByText("Earlier revision")).toBeInTheDocument();
    expect(
      within(oldItem as HTMLElement).getByText(
        /Made for revision 1 of the fact\. The fact has since been corrected \(now revision 2\)/,
      ),
    ).toBeInTheDocument();
    expect(within(oldItem as HTMLElement).getByText(/not moved to the new words/)).toBeVisible();
    // The mapping of the revision the fact has now carries no such mark.
    expect(within(newItem as HTMLElement).queryByText("Earlier revision")).toBeNull();
    expect(
      within(newItem as HTMLElement).getByText(
        "For revision 2 of the fact, as a reviewer corrected it.",
      ),
    ).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("shows no converted value when the API sends none, as for a unit a reviewer rejected", async () => {
    const rejectedUnit = { ...UNIT, verification_state: "rejected" as const, quantity: null };
    serve({ runs: [normalizationRun()], mappings: [rejectedUnit] });
    renderMappings();
    await screen.findByRole("checkbox", { name: "Include rejected mappings" });
    await userEvent
      .setup()
      .click(screen.getByRole("checkbox", { name: "Include rejected mappings" }));
    const list = await screen.findByRole("list", { name: "Mappings of this version" });
    expect(within(list).getByText("Rejected")).toBeInTheDocument();
    expect(within(list).queryByText(/Computed:/)).toBeNull();
  });

  it("leaves rejected mappings out until asked, and then labels them", async () => {
    const rejected = mapping({ id: "m-9", source_text: "weird", verification_state: "rejected" });
    const fake = serve({ runs: [normalizationRun()], mappings: [DIABETES, rejected] });
    renderMappings();
    const user = userEvent.setup();

    await screen.findByText("type 2 diabetes mellitus");
    expect(screen.queryByText("weird")).toBeNull();
    expect(fake.mappingRequests.at(-1)?.get("include_rejected")).toBeNull();

    await user.click(screen.getByRole("checkbox", { name: "Include rejected mappings" }));
    expect(await screen.findByText("weird")).toBeInTheDocument();
    expect(screen.getByText("Rejected")).toBeInTheDocument();
    expect(fake.mappingRequests.at(-1)?.get("include_rejected")).toBe("true");
  });

  it("loads more when there is another page", async () => {
    const many = Array.from({ length: 3 }, (_, n) =>
      mapping({ id: `m-${n}`, fact_id: `f-${n}`, source_text: `wording ${n}` }),
    );
    serve({ runs: [normalizationRun()], mappings: many, pageSize: 2 });
    renderMappings();
    const user = userEvent.setup();
    await screen.findByText("wording 0");
    expect(screen.queryByText("wording 2")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Load more" }));
    expect(await screen.findByText("wording 2")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
  });

  it("says a run found nothing to map, rather than showing an unexplained empty list", async () => {
    serve({ runs: [normalizationRun({ proposals_accepted: 0 })], mappings: [] });
    renderMappings();
    expect(await screen.findByText("No wording was matched")).toBeInTheDocument();
  });

  it("shows an error with a way to retry when the mappings cannot be read", async () => {
    serve({ runs: [normalizationRun()] });
    server.use(
      http.get(`${BASE}/mappings`, () =>
        HttpResponse.json(problem(500, "internal_error"), { status: 500 }),
      ),
    );
    renderMappings();
    expect(
      await screen.findByText("The mappings could not be loaded. Try again."),
    ).toBeInTheDocument();
  });

  it("is available in Thai, with the kind of system said in Thai", async () => {
    serve({ runs: [normalizationRun()], mappings: [DIABETES] });
    await setLanguage("th");
    renderMappings();
    expect(await screen.findByText("การจับคู่ศัพท์กับแนวคิด")).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByText("ชุดตัวอย่างในเครื่อง ไม่ใช่มาตรฐาน")).toBeInTheDocument(),
    );
    expect(screen.getByText("ใช้ถ้อยคำเดียวกับแนวคิด")).toBeInTheDocument();
  });
});
