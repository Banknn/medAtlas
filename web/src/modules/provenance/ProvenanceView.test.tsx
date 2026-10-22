import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { Route, Routes } from "react-router";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import {
  apiPath,
  decisionRecord,
  fact,
  factEvidence,
  problem,
  provenance,
  provenanceCall,
  provenanceRun,
  revisionRecord,
} from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { FactProvenancePage } from "@/pages/FactProvenancePage";

const URL = apiPath("/api/v1/facts/f-1/provenance");

function serve(answer: object | Response = provenance()) {
  const calls: string[] = [];
  server.use(
    http.get(URL, ({ request }) => {
      calls.push(request.url);
      return answer instanceof Response ? answer : HttpResponse.json(answer);
    }),
  );
  return calls;
}

function open() {
  return renderWithProviders(
    <Routes>
      <Route path="/facts/:factId/provenance" element={<FactProvenancePage />} />
      <Route path="/review" element={<p>The review page</p>} />
      <Route path="/documents/:documentId/versions/:versionId" element={<p>The document</p>} />
    </Routes>,
    "/facts/f-1/provenance",
  );
}

const section = async (name: string) => {
  const found = (await screen.findByRole("heading", { name })).closest("section");
  if (!found) throw new Error(`no section named ${name}`);
  return found as HTMLElement;
};

describe("the provenance page", () => {
  it("shows the fact, the three labels, and what each label means, without saying it is true", async () => {
    serve();
    open();
    const fact = await section("The fact");
    expect(await within(fact).findByText("type 2 diabetes mellitus")).toBeInTheDocument();
    expect(within(fact).getByText("AI-extracted")).toBeInTheDocument();
    expect(within(fact).getByText("Unverified")).toBeInTheDocument();
    expect(within(fact).getByText("Stated")).toBeInTheDocument();
    expect(within(fact).getByText("No person has checked it.")).toBeInTheDocument();
    expect(screen.queryByText(/is true|is correct/i)).not.toBeInTheDocument();
  });

  it("names the document by file, version, type, and the hash of its bytes, and links to it", async () => {
    serve();
    open();
    const document = await section("Source document");
    expect(await within(document).findByText("discharge.txt")).toBeInTheDocument();
    expect(within(document).getByText("Discharge summary")).toBeInTheDocument();
    expect(
      within(document).getByText(
        /^a3f5c1d2e4b6a8c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4$/,
      ),
    ).toBeInTheDocument();
    expect(within(document).getByText(/exact bytes of this version/)).toBeInTheDocument();
    expect(within(document).getByRole("link", { name: "Open this version" })).toHaveAttribute(
      "href",
      "/documents/d-1/versions/v-1",
    );
    // The way back names the file too.
    expect(screen.getByRole("link", { name: /Back to discharge\.txt/ })).toHaveAttribute(
      "href",
      "/documents/d-1/versions/v-1",
    );
  });

  it("lists each piece of evidence with its role, its place, and the extraction that found it", async () => {
    const time = factEvidence({
      id: "e-time",
      role: "context",
      quote: "on 2024-03-04",
      segment_path: "p2",
      start_offset: 10,
      end_offset: 23,
      segment_text: "Seen on 2024-03-04 for review.",
    });
    serve(
      provenance({
        fact: fact({ evidence: [time, factEvidence()] }),
        runs: [provenanceRun({ evidence_ids: ["e-1", "e-time"] })],
      }),
    );
    open();
    const evidence = await section("Evidence");
    const items = await within(evidence).findAllByRole("listitem");
    // The evidence that supports the fact comes before the evidence of where its time is stated.
    expect(within(items[0] as HTMLElement).getByText("Supports the fact")).toBeInTheDocument();
    expect(
      within(items[1] as HTMLElement).getByText("Where its time is stated"),
    ).toBeInTheDocument();
    expect(
      within(items[0] as HTMLElement).getByText("type 2 diabetes mellitus"),
    ).toBeInTheDocument();
    expect(
      within(items[0] as HTMLElement).getByText("Characters 17 to 40 of that passage"),
    ).toBeInTheDocument();
    const found = within(items[0] as HTMLElement).getByRole("link", { name: "Extraction 1" });
    expect(found).toHaveAttribute("href", "#run-x-1");
  });

  it("says which extraction created the fact and which found it again, with method, prompt, and model", async () => {
    serve(
      provenance({
        runs: [
          provenanceRun(),
          provenanceRun({
            run_id: "x-2",
            is_producer: false,
            model: "recorded-model-2",
            prompt: { name: "extract_facts", version: 3 },
            evidence_ids: [],
            proposals_accepted: 4,
            proposals_corroborated: 4,
            proposals_rejected: 0,
          }),
        ],
      }),
    );
    open();
    const runs = await section("How it was found");
    expect(
      await within(runs).findByRole("heading", { name: "Extraction 1: created this fact" }),
    ).toBeInTheDocument();
    expect(
      within(runs).getByRole("heading", { name: "Extraction 2: found it again" }),
    ).toBeInTheDocument();
    const first = runs.querySelector("#run-x-1") as HTMLElement;
    expect(within(first).getByText("extract_facts 2")).toBeInTheDocument();
    expect(within(first).getByText("extract_facts, version 2")).toBeInTheDocument();
    expect(within(first).getByText("replay · recorded-model-1")).toBeInTheDocument();
    expect(within(first).getByText("Succeeded")).toBeInTheDocument();
    expect(
      within(first).getByText("3 passed the checks (0 matched facts already stored), 1 rejected"),
    ).toBeInTheDocument();
    expect(within(first).getByText(/Parse plain_text 1, finished/)).toBeInTheDocument();
    const second = runs.querySelector("#run-x-2") as HTMLElement;
    expect(within(second).getByText("extract_facts, version 3")).toBeInTheDocument();
    expect(
      within(second).getByText("4 passed the checks (4 matched facts already stored), 0 rejected"),
    ).toBeInTheDocument();
  });

  it("lists the calls given the passage as records, and says it cannot tell which produced the fact", async () => {
    serve(
      provenance({
        runs: [
          provenanceRun({
            calls_total: 3,
            calls: [
              provenanceCall({
                id: "c-1",
                attempt: 1,
                outcome: "unparseable",
                reason_codes: ["json_invalid"],
                input_tokens: null,
                output_tokens: null,
                payload_state: "none",
              }),
              provenanceCall({
                id: "c-2",
                attempt: 2,
                retry_of_invocation_id: "c-1",
                outcome: "ok",
                payload_state: "purged",
              }),
            ],
          }),
        ],
      }),
    );
    open();
    const calls = (await screen.findByRole("heading", { name: "Model calls given this passage" }))
      .parentElement as HTMLElement;
    expect(within(calls).getByText(/not which one produced the fact/)).toBeInTheDocument();
    expect(within(calls).getByText("2 of 3 calls in this extraction")).toBeInTheDocument();
    const [first, second] = within(calls).getAllByRole("listitem");
    expect(within(first as HTMLElement).getByText("Attempt 1")).toBeInTheDocument();
    expect(
      within(first as HTMLElement).getByText("The reply could not be read"),
    ).toBeInTheDocument();
    expect(within(first as HTMLElement).getByText("json_invalid")).toBeInTheDocument();
    expect(within(first as HTMLElement).getByText("None was kept")).toBeInTheDocument();
    expect(within(first as HTMLElement).queryByText(/Tokens/)).not.toBeInTheDocument();
    expect(
      within(second as HTMLElement).getByText("A retry of the call before it"),
    ).toBeInTheDocument();
    expect(within(second as HTMLElement).getByText("Answered")).toBeInTheDocument();
    // A purged payload is stated, and nothing of the reply is ever shown.
    expect(within(second as HTMLElement).getByText("Cleared")).toBeInTheDocument();
    expect(within(second as HTMLElement).getByText("412 in, 96 out")).toBeInTheDocument();
    expect(within(second as HTMLElement).getByText("1,830 ms")).toBeInTheDocument();
  });

  it("says so when no call saw the passage, and when the extraction made none", async () => {
    serve(
      provenance({
        runs: [
          provenanceRun({ calls: [], calls_total: 2 }),
          provenanceRun({ run_id: "x-2", is_producer: false, calls: [], calls_total: 0 }),
        ],
      }),
    );
    open();
    expect(
      await screen.findByText("No recorded call in this extraction was given this passage."),
    ).toBeInTheDocument();
    expect(screen.getByText("This extraction made no recorded calls.")).toBeInTheDocument();
  });

  it("shows a failed extraction with its error code and a run that is still going", async () => {
    serve(
      provenance({
        runs: [
          provenanceRun({
            status: "failed",
            error_code: "model_refused",
            proposals_accepted: null,
            proposals_corroborated: null,
            proposals_rejected: null,
            finished_at: null,
          }),
        ],
      }),
    );
    open();
    expect(await screen.findByText("Failed")).toBeInTheDocument();
    expect(screen.getByText("model_refused")).toBeInTheDocument();
    expect(screen.queryByText(/passed the checks/)).not.toBeInTheDocument();
  });

  it("shows the decisions and the revisions of a corrected fact, the original kept", async () => {
    serve(
      provenance({
        history: {
          decisions: [
            decisionRecord({
              decision: "correct",
              to_state: "corrected",
              revision_number: 2,
              reason: "The report calls it type 2 DM",
            }),
          ],
          revisions: [
            revisionRecord(),
            revisionRecord({
              revision_number: 2,
              written_by: "reviewer",
              run_id: null,
              reviewer_id: "u-1",
              content: {
                fact_type: "condition",
                condition_text: "type 2 DM",
                polarity: "affirmed",
                experiencer: "subject",
                modality: "actual",
                certainty: "stated",
              },
            }),
          ],
        },
      }),
    );
    open();
    const history = await section("Review history");
    expect(await within(history).findByText(/Corrected by Local user/)).toBeInTheDocument();
    expect(within(history).getByText("The report calls it type 2 DM")).toBeInTheDocument();
    expect(within(history).getByText("Revision 1, found by the model")).toBeInTheDocument();
    expect(within(history).getByText("Revision 2, written by a reviewer")).toBeInTheDocument();
    expect(within(history).getByText("type 2 DM")).toBeInTheDocument();
  });

  it("says nobody has decided when nobody has", async () => {
    serve();
    open();
    expect(await screen.findByText("Nobody has decided this fact yet.")).toBeInTheDocument();
  });

  it("links to the review page for the fact", async () => {
    serve();
    open();
    expect(await screen.findByRole("link", { name: "Review this fact" })).toHaveAttribute(
      "href",
      "/review?fact=f-1&state=unverified",
    );
  });

  it("has in-page links to each part, so a reader can jump to the part they came for", async () => {
    serve();
    open();
    const nav = await screen.findByRole("navigation", { name: "On this page" });
    expect(
      within(nav)
        .getAllByRole("link")
        .map((l) => l.getAttribute("href")),
    ).toEqual([
      "#explorer-fact",
      "#explorer-document",
      "#explorer-evidence",
      "#explorer-runs",
      "#explorer-history",
    ]);
  });
});

describe("the provenance page when the record cannot be shown", () => {
  it("says the fact was not found for a 404, and offers the way back to the documents", async () => {
    serve(HttpResponse.json(problem(404, "fact_not_found"), { status: 404 }));
    open();
    expect(await screen.findByText("This fact was not found")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to documents" })).toHaveAttribute(
      "href",
      "/documents",
    );
  });

  it("offers a retry after another failure, and shows the record once it works", async () => {
    let attempts = 0;
    server.use(
      http.get(URL, () =>
        attempts++ === 0 ? HttpResponse.error() : HttpResponse.json(provenance()),
      ),
    );
    open();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The record could not be loaded. Try again.",
    );
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "The fact" })).toBeInTheDocument();
  });

  it("announces loading", () => {
    server.use(http.get(URL, () => new Promise(() => {})));
    open();
    expect(screen.getByRole("status")).toHaveTextContent("Loading the record…");
  });
});

describe("the provenance page is accessible and available in Thai", () => {
  it("has no accessibility violations in English", async () => {
    serve(
      provenance({
        history: { decisions: [decisionRecord()], revisions: [revisionRecord()] },
        runs: [provenanceRun(), provenanceRun({ run_id: "x-2", is_producer: false })],
      }),
    );
    const { container } = open();
    await screen.findByRole("heading", { name: "How it was found" });
    await expectNoAxeViolations(container);
  });

  it("has no accessibility violations in Thai, and every label is Thai", async () => {
    await setLanguage("th");
    try {
      serve(
        provenance({ history: { decisions: [decisionRecord()], revisions: [revisionRecord()] } }),
      );
      const { container } = open();
      expect(await screen.findByRole("heading", { name: "ที่มาของข้อเท็จจริงนี้" })).toBeInTheDocument();
      expect(await screen.findByRole("heading", { name: "เอกสารต้นฉบับ" })).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "หลักฐาน" })).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "วิธีที่พบ" })).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "ประวัติการตรวจสอบ" })).toBeInTheDocument();
      await expectNoAxeViolations(container);
    } finally {
      await setLanguage("en");
    }
  });

  it("does not ask for the record twice on one visit", async () => {
    const calls = serve();
    open();
    await screen.findByRole("heading", { name: "The fact" });
    await waitFor(() => expect(calls).toHaveLength(1));
  });
});
