import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { apiPath, concept, fact, factEvidence, mapping, problem } from "@/core/test/fixtures";
import { serveMappingReview } from "@/core/test/mappingServer";
import { nth } from "@/core/test/nth";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { MappingReview } from "./MappingReview";

const DIABETES_FACT = fact();
const SOB_FACT = fact({
  id: "f-2",
  condition_text: "SOB",
  evidence: [
    factEvidence({
      id: "e-9",
      quote: "SOB",
      segment_text: "She reports SOB on exertion.",
      start_offset: 12,
      end_offset: 15,
    }),
  ],
});
const DIABETES = mapping();
const SOB = mapping({
  id: "m-2",
  fact_id: "f-2",
  source_text: "SOB",
  method: "ai_suggested",
  concept: concept({ id: "c-2", code: "COND-DYSPNOEA", display: "Shortness of breath" }),
});
const RULE = mapping({
  id: "m-4",
  fact_id: "f-4",
  source_text: "high blood pressure",
  method: "rule",
  concept: concept({ id: "c-4", code: "COND-HYPERTENSION", display: "Hypertension" }),
});

const ALL = [
  { mapping: DIABETES, fact: DIABETES_FACT },
  { mapping: SOB, fact: SOB_FACT },
  { mapping: RULE, fact: fact({ id: "f-4", condition_text: "high blood pressure" }) },
];

function renderReview(route = "/terminology/review") {
  return renderWithProviders(<MappingReview />, route);
}

/** The titles of the mappings in the queue, in order. */
async function queueTitles() {
  const list = await screen.findByRole("list", { name: "Mappings" });
  return within(list)
    .getAllByRole("button")
    .map((button) => button.querySelector("span:nth-child(2)")?.textContent);
}

describe("MappingReview: the queue", () => {
  it("lists what a model suggested first, then a synonym, then the same words, and opens the first", async () => {
    serveMappingReview(ALL);
    const { container } = renderReview();

    expect(await queueTitles()).toEqual(["SOB", "high blood pressure", "type 2 diabetes mellitus"]);
    const detail = await screen.findByRole("article");
    expect(within(detail).getByRole("heading", { level: 2, name: "SOB" })).toBeInTheDocument();
    expect(screen.getByText(/What a model suggested comes first/)).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("shows how each was found and which concept it was matched to", async () => {
    serveMappingReview(ALL);
    renderReview();
    const list = await screen.findByRole("list", { name: "Mappings" });
    const buttons = within(list).getAllByRole("button");
    const [first, second, third] = [nth(buttons, 0), nth(buttons, 1), nth(buttons, 2)];
    expect(within(first).getByText("Matched to Shortness of breath")).toBeInTheDocument();
    expect(within(first).getByText("Suggested by AI")).toBeInTheDocument();
    expect(within(second).getByText("Listed synonym")).toBeInTheDocument();
    expect(within(third).getByText("Same words as the concept")).toBeInTheDocument();
    expect(within(third).getByText("From note.txt · SYN-0001")).toBeInTheDocument();
  });

  it("says nothing is left, and each other state says what it holds", async () => {
    serveMappingReview([]);
    renderReview();
    expect(await screen.findByText("Nothing left to review")).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Verified" }));
    expect(await screen.findByText("No verified mappings")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Rejected" }));
    expect(await screen.findByText("No rejected mappings")).toBeInTheDocument();
  });

  it("keeps what is shown in the address, so a link opens that mapping in that state", async () => {
    serveMappingReview(ALL);
    renderReview("/terminology/review?mapping=m-4&state=unverified");
    const article = await screen.findByRole("article");
    expect(
      within(article).getByRole("heading", { level: 2, name: "high blood pressure" }),
    ).toBeInTheDocument();
  });

  it("offers a kind-of-wording filter and asks the server for it", async () => {
    const fake = serveMappingReview(ALL);
    renderReview();
    const user = userEvent.setup();
    await screen.findByRole("list", { name: "Mappings" });
    await user.click(screen.getByRole("button", { name: "Condition" }));
    await waitFor(() => expect(fake.listRequests.at(-1)?.get("field")).toBe("condition_text"));
    await user.click(screen.getByRole("button", { name: "Unit" }));
    expect(await screen.findByText("None of this kind")).toBeInTheDocument();
  });

  it("shows an error with a way to retry when the queue cannot be read", async () => {
    server.use(
      http.get(apiPath("/api/v1/review/mappings"), () =>
        HttpResponse.json(problem(500, "internal_error"), { status: 500 }),
      ),
    );
    renderReview();
    expect(
      await screen.findByText("The mappings could not be loaded. Try again."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});

describe("MappingReview: one mapping beside the words it came from", () => {
  it("shows the fact, the concept, and the document paragraph with the cited words marked", async () => {
    serveMappingReview(ALL);
    renderReview();
    const article = await screen.findByRole("article");

    const factPane = within(article).getByRole("region", { name: "The fact" });
    expect(within(factPane).getByText("SOB")).toBeInTheDocument();
    const conceptPane = within(article).getByRole("region", { name: "Matched concept" });
    expect(within(conceptPane).getByText("Shortness of breath")).toBeInTheDocument();
    expect(within(conceptPane).getByText("COND-DYSPNOEA")).toBeInTheDocument();
    expect(
      within(conceptPane).getByText(/a model chose this concept from the list it was shown/),
    ).toBeInTheDocument();
    const sourcePane = within(article).getByRole("region", { name: "In the document" });
    expect(within(sourcePane).getByText("SOB", { selector: "mark" })).toBeInTheDocument();
    expect(within(sourcePane).getByText(/She reports/)).toBeInTheDocument();
  });

  it("names the method, model, and prompt only where there is one", async () => {
    serveMappingReview(ALL);
    renderReview();
    const user = userEvent.setup();
    const article = await screen.findByRole("article");
    await user.click(within(article).getByText("How it was found", { selector: "summary" }));
    expect(within(article).getByText("normalize_terms 1")).toBeInTheDocument();
    expect(within(article).getByText("replay · recorded-model-1")).toBeInTheDocument();
    expect(within(article).getByText("suggest_concepts 1")).toBeInTheDocument(); // the model suggested this one

    await user.click(screen.getByRole("button", { name: /high blood pressure/ }));
    const second = await screen.findByRole("heading", { level: 2, name: "high blood pressure" });
    expect(second).toBeInTheDocument();
    expect(screen.queryByText("suggest_concepts 1")).toBeNull(); // no model took part in this one
  });

  it("offers verify and reject, and no way to correct", async () => {
    serveMappingReview(ALL);
    renderReview();
    const article = await screen.findByRole("article");
    expect(within(article).getByRole("button", { name: "Verify" })).toBeEnabled();
    expect(within(article).getByRole("button", { name: "Reject…" })).toBeEnabled();
    expect(within(article).queryByRole("button", { name: /Correct/ })).toBeNull();
    expect(
      within(article).getByText(/There is no way to pick another concept here/),
    ).toBeInTheDocument();
  });

  it("says when the fact was corrected after the mapping was made", async () => {
    serveMappingReview([
      {
        mapping: { ...DIABETES, revision_number: 1, current_revision_number: 2 },
        fact: { ...DIABETES_FACT, revision_number: 2 },
      },
    ]);
    renderReview();
    const article = await screen.findByRole("article");
    expect(within(article).getByText("Earlier revision")).toBeInTheDocument();
    expect(within(article).getByText(/Made for revision 1 of the fact/)).toBeInTheDocument();
    expect(within(article).getByText(/now revision 2/)).toBeInTheDocument();
  });

  it("marks an earlier-revision mapping in the queue, before it is opened", async () => {
    const earlier = { ...SOB, revision_number: 1, current_revision_number: 2 };
    serveMappingReview([
      { mapping: earlier, fact: { ...SOB_FACT, revision_number: 2 } },
      { mapping: RULE, fact: fact({ id: "f-4", condition_text: "high blood pressure" }) },
    ]);
    renderReview();
    const list = await screen.findByRole("list", { name: "Mappings" });
    const [first, second] = within(list).getAllByRole("button");
    expect(within(first as HTMLElement).getByText("Earlier revision")).toBeInTheDocument();
    expect(within(second as HTMLElement).queryByText("Earlier revision")).toBeNull();
  });

  it("shows an error when the chosen mapping cannot be found", async () => {
    serveMappingReview(ALL);
    renderReview("/terminology/review?mapping=missing");
    expect(
      await screen.findByText("The mapping could not be loaded. Try again."),
    ).toBeInTheDocument();
  });

  it("moves focus to the heading of the mapping chosen, so it is read first", async () => {
    serveMappingReview(ALL);
    renderReview();
    const user = userEvent.setup();
    await screen.findByRole("heading", { level: 2, name: "SOB" });
    await user.click(screen.getByRole("button", { name: /high blood pressure/ }));
    const heading = await screen.findByRole("heading", { level: 2, name: "high blood pressure" });
    await waitFor(() => expect(heading).toHaveFocus());
  });
});

describe("MappingReview: deciding", () => {
  it("verifies, naming the decision number it saw, says so, and carries on with the next", async () => {
    const fake = serveMappingReview(ALL);
    renderReview();
    const user = userEvent.setup();
    const article = await screen.findByRole("article");
    await user.click(within(article).getByRole("button", { name: "Verify" }));

    expect(await screen.findByText("Verified.")).toBeInTheDocument();
    expect(fake.requests).toEqual([
      {
        mappingId: "m-2",
        body: { decision: "verify", expected_decision_number: null, reason: null },
      },
    ]);
    // The queue moves on to the next mapping, and the decided one has left it.
    expect(
      await screen.findByRole("heading", { level: 2, name: "high blood pressure" }),
    ).toBeInTheDocument();
    expect(await queueTitles()).toEqual(["high blood pressure", "type 2 diabetes mellitus"]);
  });

  it("names the decision number a reopened mapping already has, so a stale page is refused", async () => {
    // Verified and reopened before: its latest decision is number 2, and it is unverified again.
    const fake = serveMappingReview([{ mapping: SOB, fact: SOB_FACT, decisionNumber: 2 }]);
    renderReview();
    const user = userEvent.setup();
    await user.click(
      within(await screen.findByRole("article")).getByRole("button", { name: "Verify" }),
    );
    expect(await screen.findByText("Verified.")).toBeInTheDocument();
    expect(nth(fake.requests, 0).body.expected_decision_number).toBe(2);
    expect(fake.entries.get("m-2")?.decisionNumber).toBe(3);
  });

  it("undoes the last decision as a reopening, naming the number that decision got", async () => {
    const fake = serveMappingReview(ALL);
    renderReview();
    const user = userEvent.setup();
    await user.click(
      within(await screen.findByRole("article")).getByRole("button", { name: "Verify" }),
    );
    await user.click(await screen.findByRole("button", { name: "Undo" }));

    expect(await screen.findByText("Reopened. It is unverified again.")).toBeInTheDocument();
    expect(fake.requests.at(-1)).toEqual({
      mappingId: "m-2",
      body: { decision: "reopen", expected_decision_number: 1, reason: null },
    });
    expect(fake.entries.get("m-2")?.mapping.verification_state).toBe("unverified");
  });

  it("rejects only with a reason, and keeps the rejected mapping where it can be reopened", async () => {
    const fake = serveMappingReview(ALL);
    renderReview();
    const user = userEvent.setup();
    const article = await screen.findByRole("article");
    await user.click(within(article).getByRole("button", { name: "Reject…" }));

    const form = within(article).getByRole("textbox", { name: "Reason" });
    expect(form).toHaveFocus();
    // The reviewer is told, before deciding, that a rejection blocks the wording (ADR-0020 D1).
    expect(
      within(article).getByText(/not matched again for this revision of the fact/),
    ).toBeInTheDocument();
    await user.click(within(article).getByRole("button", { name: "Reject mapping" }));
    expect(await within(article).findByText("Give a reason.")).toBeInTheDocument();
    expect(fake.requests).toEqual([]); // nothing was sent without a reason

    await user.type(form, "A different condition");
    await user.click(within(article).getByRole("button", { name: "Reject mapping" }));
    expect(await screen.findByText("Rejected. It is kept for the record.")).toBeInTheDocument();
    expect(nth(fake.requests, 0).body).toEqual({
      decision: "reject",
      expected_decision_number: null,
      reason: "A different condition",
    });

    await user.click(screen.getByRole("button", { name: "Rejected" }));
    const list = await screen.findByRole("list", { name: "Mappings" });
    expect(within(list).getByText("SOB")).toBeInTheDocument();
  });

  it("closes the reject form with Escape", async () => {
    serveMappingReview(ALL);
    renderReview();
    const user = userEvent.setup();
    const article = await screen.findByRole("article");
    await user.click(within(article).getByRole("button", { name: "Reject…" }));
    await user.keyboard("{Escape}");
    expect(within(article).queryByRole("textbox", { name: "Reason" })).toBeNull();
    expect(within(article).getByRole("button", { name: "Verify" })).toBeInTheDocument();
  });

  it("reopens a decided mapping from its list, and shows it unverified again", async () => {
    const fake = serveMappingReview([
      { mapping: { ...SOB, verification_state: "verified" }, fact: SOB_FACT, decisionNumber: 1 },
    ]);
    renderReview("/terminology/review?state=verified");
    const user = userEvent.setup();
    const article = await screen.findByRole("article");
    expect(within(article).getByText(/This mapping has been decided/)).toBeInTheDocument();
    expect(within(article).queryByRole("button", { name: "Verify" })).toBeNull();
    await user.click(within(article).getByRole("button", { name: "Reopen" }));
    expect(await screen.findByText("Reopened. It is unverified again.")).toBeInTheDocument();
    expect(nth(fake.requests, 0).body.expected_decision_number).toBe(1);
  });

  it("refuses to overwrite a mapping that was decided elsewhere, and says so", async () => {
    const fake = serveMappingReview(ALL);
    renderReview();
    const user = userEvent.setup();
    const article = await screen.findByRole("article");
    const entry = fake.entries.get("m-2");
    if (entry) entry.decisionNumber = 4; // someone else decided it after this page opened it
    await user.click(within(article).getByRole("button", { name: "Verify" }));
    expect(
      await within(article).findByText(
        "This mapping was decided somewhere else after you opened it. The latest version is shown.",
      ),
    ).toBeInTheDocument();
    expect(entry?.mapping.verification_state).toBe("unverified");
  });

  it("says why a decision is not possible", async () => {
    const fake = serveMappingReview(ALL);
    renderReview();
    const user = userEvent.setup();
    const article = await screen.findByRole("article");
    fake.refuseNext = { status: 409, code: "invalid_transition" };
    await user.click(within(article).getByRole("button", { name: "Verify" }));
    expect(
      await within(article).findByText(
        "That decision is not possible for the mapping as it is now.",
      ),
    ).toBeInTheDocument();
  });

  it("shows every decision about a mapping, with who and why", async () => {
    serveMappingReview(ALL);
    renderReview();
    const user = userEvent.setup();
    const article = await screen.findByRole("article");
    expect(
      await within(article).findByText("Nobody has decided this mapping yet."),
    ).toBeInTheDocument();
    await user.click(within(article).getByRole("button", { name: "Reject…" }));
    await user.type(within(article).getByRole("textbox", { name: "Reason" }), "Not what it says");
    await user.click(within(article).getByRole("button", { name: "Reject mapping" }));

    await user.click(await screen.findByRole("button", { name: "Rejected" }));
    await user.click(await screen.findByRole("button", { name: /SOB/ }));
    const history = await screen.findByRole("region", { name: "History" });
    expect(await within(history).findByText(/Rejected by Local user/)).toBeInTheDocument();
    expect(within(history).getByText("Not what it says")).toBeInTheDocument();
  });
});

describe("MappingReview: in Thai", () => {
  it("is read in Thai, including how it was found and what to do", async () => {
    serveMappingReview(ALL);
    await setLanguage("th");
    renderReview();
    const article = await screen.findByRole("article");
    expect(within(article).getByRole("button", { name: "ยืนยัน" })).toBeInTheDocument();
    expect(within(article).getByRole("button", { name: "ปฏิเสธ…" })).toBeInTheDocument();
    expect(within(article).getByText("แนวคิดที่จับคู่", { selector: "h3" })).toBeInTheDocument();
    expect(within(article).getAllByText("เสนอโดย AI").length).toBeGreaterThan(0);
  });

  it("does not promise another concept later, and says a reject can only be reopened, not redone", async () => {
    // ADR-0020 D1: choosing another concept is not built and not planned, and a rejected mapping is
    // not matched again for its revision. The Thai must say neither "not yet" nor "open a new mapping".
    serveMappingReview(ALL);
    await setLanguage("th");
    renderReview();
    const user = userEvent.setup();
    const article = await screen.findByRole("article");
    const hint = within(article).getByText(/เลือกแนวคิดอื่นแทนไม่ได้/);
    expect(hint.textContent).not.toContain("ยังเลือก");
    await user.click(within(article).getByRole("button", { name: "ปฏิเสธ…" }));
    const note = within(article).getByText(/จะไม่ถูกจับคู่อีกสำหรับฉบับแก้ไขนี้/);
    expect(note.textContent).toContain("ต้องแก้ไขข้อเท็จจริงจึงจะได้การจับคู่ใหม่");
    expect(note.textContent?.trim().endsWith("เปิดการจับคู่นี้ใหม่ได้")).toBe(true);
    expect(note.textContent).not.toContain("เปิดการจับคู่ใหม่ได้");
  });
});
