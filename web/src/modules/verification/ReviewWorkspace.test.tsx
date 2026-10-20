import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { useLocation } from "react-router";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import {
  apiPath,
  fact,
  factEvidence,
  medicationFact,
  observationFact,
  problem,
} from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { type FakeReview, serveReview } from "@/core/test/reviewServer";
import { server } from "@/core/test/server";
import { ReviewWorkspace } from "./ReviewWorkspace";

const LIST = apiPath("/api/v1/review/facts");

/** The address, so a test can see what the workspace keeps there. */
function Where() {
  const { search } = useLocation();
  return <p data-testid="where">{search}</p>;
}

function renderWorkspace(route = "/review") {
  return renderWithProviders(
    <>
      <ReviewWorkspace />
      <Where />
    </>,
    route,
  );
}

const where = () => screen.getByTestId("where").textContent ?? "";
const params = () => new URLSearchParams(where());

// "no chest pain" sits at 45 to 58 of the shared sample sentence.
const DIABETES = fact({ id: "f-1" });
const CHEST_PAIN = fact({
  id: "f-4",
  condition_text: "chest pain",
  polarity: "negated",
  certainty: "hedged",
  evidence: [factEvidence({ id: "e-4", quote: "chest pain", start_offset: 48, end_offset: 58 })],
});
const HAEMOGLOBIN = observationFact();
const METFORMIN = medicationFact();

// The queue puts a fact the document is unsure of first, then the rest in the order they came.
const QUEUE = [{ fact: DIABETES }, { fact: CHEST_PAIN, reasons: ["certainty_hedged" as const] }];

const queueList = () => screen.getByRole("list", { name: "Facts" });
const queueTitles = () =>
  within(queueList())
    .getAllByRole("button")
    .map((button) => button.querySelector("span:nth-of-type(2)")?.textContent);
const openFact = (name: string) => screen.findByRole("article", { name });

async function chooseState(name: "To review" | "Verified" | "Corrected" | "Rejected") {
  const group = screen.getByRole("group", { name: "Show" });
  await userEvent.click(within(group).getByRole("button", { name }));
}

describe("ReviewWorkspace: what it shows", () => {
  it("shows a loading state, then the queue with the facts the document is unsure of first, and why", async () => {
    serveReview(QUEUE);
    renderWorkspace();
    expect(screen.getByText("Loading facts…")).toBeInTheDocument();
    await waitFor(() => expect(queueTitles()).toEqual(["chest pain", "type 2 diabetes mellitus"]));
    const first = within(queueList()).getAllByRole("button")[0];
    expect(within(first as HTMLElement).getByText("The document itself is unsure")).toBeVisible();
    expect(screen.getByText(/Facts the document itself is unsure of/)).toBeInTheDocument();
  });

  it("opens the first fact beside the words it points to, marked in place, with what it is", async () => {
    serveReview(QUEUE);
    renderWorkspace();
    const detail = await openFact("chest pain");
    expect(params().get("fact")).toBe("f-4");

    // What the model found, and the document, side by side.
    expect(within(detail).getByRole("heading", { name: "What the model found" })).toBeVisible();
    expect(within(detail).getByRole("heading", { name: "In the document" })).toBeVisible();
    expect(within(detail).getByText("As the model found it")).toBeVisible();
    const marked = detail.querySelector("mark");
    expect(marked).toHaveTextContent("chest pain");
    expect(within(detail).getByText("Location p1")).toBeVisible();

    // Origin, verification, and certainty are always present and mean different things.
    expect(within(detail).getByText("AI-extracted")).toBeVisible();
    expect(within(detail).getByText("Unverified")).toBeVisible();
    expect(within(detail).getByText("Hedged")).toBeVisible();
    expect(within(detail).getByText("The document itself is unsure")).toBeVisible();

    // How it was found is one step away: the method, the prompt, and the model, each on its own line.
    expect(within(detail).getByText("How it was found")).toBeInTheDocument();
    expect(within(detail).getByText("extract_conditions 1")).toBeInTheDocument();
    expect(within(detail).getByText("replay · recorded-model-1")).toBeInTheDocument();
    const prompt = within(detail).getByText("Prompt", { selector: "dt" });
    expect(prompt.nextElementSibling).toHaveTextContent("extract_facts, version 1");
    // The method (the pipeline component) and the prompt are different things, so they are not merged.
    expect(within(detail).getByText("Method", { selector: "dt" })).not.toBe(prompt);
    expect(
      within(detail).getByText("Method", { selector: "dt" }).nextElementSibling,
    ).toHaveTextContent("extract_conditions 1");
    expect(within(detail).getByRole("link", { name: "Open the document" })).toHaveAttribute(
      "href",
      "/documents/d-1/versions/v-1",
    );
  });

  it("shows an observation with its time and a medication statement as not an order", async () => {
    serveReview([{ fact: HAEMOGLOBIN }, { fact: METFORMIN }]);
    renderWorkspace();
    const observation = await openFact("Haemoglobin 118 g/L");
    expect(within(observation).getByText(/Mar 4, 2024/)).toBeInTheDocument();
    expect(within(observation).getByText("Where the time is stated")).toBeInTheDocument();

    await userEvent.click(within(queueList()).getByRole("button", { name: /Metformin/ }));
    const medication = await openFact("Metformin 500 mg");
    expect(within(medication).getByText("Not an order.")).toBeVisible();
    expect(within(medication).queryByRole("button", { name: /order|prescribe/i })).toBeNull();
  });

  it("opens the fact an address names, in any state, and says so when there is no such fact", async () => {
    serveReview([{ fact: DIABETES }, { fact: CHEST_PAIN }]);
    renderWorkspace("/review?fact=f-4");
    await openFact("chest pain");
    expect(screen.getByRole("button", { name: /chest pain/ })).toHaveAttribute(
      "aria-current",
      "true",
    );
    expect(screen.getByRole("button", { name: /type 2 diabetes/ })).not.toHaveAttribute(
      "aria-current",
    );
  });

  it("says when the fact in the address cannot be loaded, and offers to try again", async () => {
    serveReview([{ fact: DIABETES }]);
    renderWorkspace("/review?fact=nobody");
    expect(await screen.findByText("The fact could not be loaded. Try again.")).toBeVisible();
    expect(screen.getByRole("button", { name: "Try again" })).toBeVisible();
  });

  it("pages a long queue", async () => {
    serveReview(
      [
        { fact: DIABETES },
        { fact: CHEST_PAIN },
        { fact: fact({ id: "f-7", condition_text: "asthma" }) },
      ],
      { pageSize: 2 },
    );
    renderWorkspace();
    await waitFor(() => expect(queueTitles()).toHaveLength(2));
    await userEvent.click(screen.getByRole("button", { name: "Load more" }));
    await waitFor(() => expect(queueTitles()).toHaveLength(3));
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
  });
});

describe("ReviewWorkspace: what to list", () => {
  it("lists each state on its own, in the address, and asks the server for it", async () => {
    const fake = serveReview([
      { fact: DIABETES },
      {
        fact: fact({ id: "f-5", condition_text: "asthma", verification_state: "verified" }),
        decisionNumber: 1,
      },
    ]);
    renderWorkspace();
    await openFact("type 2 diabetes mellitus");
    const group = screen.getByRole("group", { name: "Show" });
    expect(within(group).getByRole("button", { name: "To review" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );

    await chooseState("Verified");
    await openFact("asthma");
    expect(params().get("state")).toBe("verified");
    expect(fake.listRequests.at(-1)?.get("state")).toBe("verified");
    expect(within(group).getByRole("button", { name: "Verified" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(queueTitles()).toEqual(["asthma"]);
  });

  it("limits the list to one kind and says when none of that kind is there", async () => {
    const fake = serveReview([{ fact: DIABETES }, { fact: HAEMOGLOBIN }]);
    renderWorkspace();
    await openFact("type 2 diabetes mellitus");
    const kinds = screen.getByRole("group", { name: "Kind" });

    await userEvent.click(within(kinds).getByRole("button", { name: "Observations" }));
    await openFact("Haemoglobin 118 g/L");
    expect(fake.listRequests.at(-1)?.get("fact_type")).toBe("observation");
    expect(params().get("type")).toBe("observation");
    expect(queueTitles()).toEqual(["Haemoglobin 118 g/L"]);

    await userEvent.click(within(kinds).getByRole("button", { name: "Medication statements" }));
    expect(await screen.findByText("None of this kind")).toBeVisible();
    expect(screen.getByText("No fact of this kind is in this list.")).toBeVisible();
    expect(within(kinds).getByRole("button", { name: "All" })).toBeVisible();
  });

  it.each([
    ["To review", "Nothing left to review"],
    ["Verified", "No verified facts"],
    ["Corrected", "No corrected facts"],
    ["Rejected", "No rejected facts"],
  ] as const)("says what an empty %s list means", async (name, title) => {
    serveReview([]);
    renderWorkspace();
    await screen.findByText("Nothing left to review");
    await chooseState(name);
    expect(await screen.findByText(title)).toBeVisible();
    expect(screen.getByText("Choose a fact from the list to review it.")).toBeVisible();
  });

  it("says when the list cannot be loaded, and loads it on a second try", async () => {
    serveReview(QUEUE);
    server.use(
      http.get(LIST, () => HttpResponse.json(problem(500, "internal_error"), { status: 500 }), {
        once: true,
      }),
    );
    renderWorkspace();
    expect(await screen.findByText("The facts could not be loaded. Try again.")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(queueTitles()).toHaveLength(2));
  });
});

describe("ReviewWorkspace: deciding", () => {
  it("decides nothing by itself: opening, reading, and moving between facts send no decision", async () => {
    const fake = serveReview(QUEUE);
    renderWorkspace();
    await openFact("chest pain");
    await userEvent.click(within(queueList()).getByRole("button", { name: /type 2 diabetes/ }));
    await openFact("type 2 diabetes mellitus");
    expect(fake.requests).toEqual([]);
  });

  it("verifies a fact, moves on to the next, and can undo it", async () => {
    const fake = serveReview(QUEUE);
    renderWorkspace();
    const detail = await openFact("chest pain");
    await userEvent.click(within(detail).getByRole("button", { name: "Verify" }));

    expect(await screen.findByText("Verified.")).toBeVisible();
    expect(fake.requests).toEqual([
      {
        factId: "f-4",
        body: {
          decision: "verify",
          expected_decision_number: null,
          reason: null,
          correction: null,
        },
      },
    ]);
    // It left the queue and the next fact is open.
    await openFact("type 2 diabetes mellitus");
    expect(queueTitles()).toEqual(["type 2 diabetes mellitus"]);
    expect(params().get("fact")).toBe("f-1");

    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(await screen.findByText("Reopened. It is unverified again.")).toBeVisible();
    expect(fake.requests[1]).toEqual({
      factId: "f-4",
      body: { decision: "reopen", expected_decision_number: 1, reason: null, correction: null },
    });
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
    await openFact("chest pain");
    expect(fake.entries.get("f-4")?.fact.verification_state).toBe("unverified");
    // The earlier decision is kept in the history.
    const history = await screen.findByRole("heading", { name: "Decisions" });
    const decisions = history.nextElementSibling as HTMLElement;
    expect(within(decisions).getAllByRole("listitem")).toHaveLength(2);
  });

  it("will not reject without a reason, and rejects with one", async () => {
    const fake = serveReview(QUEUE);
    renderWorkspace();
    const detail = await openFact("chest pain");
    await userEvent.click(within(detail).getByRole("button", { name: "Reject…" }));
    const reason = await screen.findByRole("textbox", { name: /Reason/ });
    expect(reason).toHaveFocus();

    await userEvent.click(screen.getByRole("button", { name: "Reject fact" }));
    expect(await screen.findByText("Give a reason.")).toBeVisible();
    expect(fake.requests).toEqual([]);

    await userEvent.type(reason, "The note says the opposite");
    await userEvent.click(screen.getByRole("button", { name: "Reject fact" }));
    expect(await screen.findByText("Rejected. It is kept for the record.")).toBeVisible();
    expect(fake.requests[0]?.body).toEqual({
      decision: "reject",
      expected_decision_number: null,
      reason: "The note says the opposite",
      correction: null,
    });

    // A rejected fact is kept: it is in the rejected list, where it can be reopened.
    await chooseState("Rejected");
    const rejected = await openFact("chest pain");
    expect(within(rejected).getByText("Rejected")).toBeVisible();
    expect(within(rejected).getByRole("button", { name: "Reopen" })).toBeVisible();
    expect(within(rejected).getByText("The note says the opposite")).toBeVisible();
  });

  it("closes a form with Escape and with Cancel, sending nothing", async () => {
    const fake = serveReview(QUEUE);
    renderWorkspace();
    const detail = await openFact("chest pain");
    await userEvent.click(within(detail).getByRole("button", { name: "Reject…" }));
    await screen.findByRole("textbox", { name: /Reason/ });
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("textbox", { name: /Reason/ })).toBeNull();

    await userEvent.click(within(detail).getByRole("button", { name: "Correct…" }));
    await screen.findByRole("heading", { name: "Correct this fact" });
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("heading", { name: "Correct this fact" })).toBeNull();
    expect(fake.requests).toEqual([]);
  });

  it("corrects a fact as a new revision beside the model's original", async () => {
    const fake = serveReview(QUEUE);
    renderWorkspace();
    const detail = await openFact("chest pain");
    await userEvent.click(within(detail).getByRole("button", { name: "Correct…" }));

    // The form starts from what the fact says now, and the time and the quote are not editable here.
    const condition = await screen.findByRole("textbox", { name: "Condition" });
    expect(condition).toHaveValue("chest pain");
    expect(screen.getByRole("combobox", { name: "Present or absent" })).toHaveValue("negated");

    await userEvent.type(screen.getByRole("textbox", { name: /Reason/ }), "Wording");
    await userEvent.click(screen.getByRole("button", { name: "Save correction" }));
    expect(
      await screen.findByText("Nothing has changed yet. Change something, or cancel."),
    ).toBeVisible();
    expect(fake.requests).toEqual([]);

    await userEvent.clear(condition);
    await userEvent.type(condition, "pain in the chest");
    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Present or absent" }),
      "affirmed",
    );
    await userEvent.click(screen.getByRole("button", { name: "Save correction" }));

    expect(await screen.findByText("Corrected. The model’s original is kept.")).toBeVisible();
    expect(fake.requests[0]?.body).toEqual({
      decision: "correct",
      expected_decision_number: null,
      reason: "Wording",
      correction: {
        fact_type: "condition",
        condition_text: "pain in the chest",
        polarity: "affirmed",
        experiencer: "subject",
        modality: "actual",
        certainty: "hedged",
      },
    });

    await chooseState("Corrected");
    const corrected = await openFact("pain in the chest");
    expect(within(corrected).getByText("Corrected")).toBeVisible();
    expect(within(corrected).getByText("As a reviewer corrected it (revision 2)")).toBeVisible();
    // The history keeps the model's original beside the correction.
    const revisions = (await within(corrected).findByRole("heading", { name: "Revisions" }))
      .nextElementSibling as HTMLElement;
    expect(within(revisions).getByText("Revision 1, found by the model")).toBeVisible();
    expect(within(revisions).getByText("Revision 2, written by a reviewer")).toBeVisible();
    expect(within(revisions).getByText("chest pain")).toBeVisible();
    expect(within(revisions).getByText("pain in the chest")).toBeVisible();
  });

  it("offers a decided fact only to be reopened, which returns it to the queue", async () => {
    const fake = serveReview([
      {
        fact: fact({ id: "f-5", condition_text: "asthma", verification_state: "verified" }),
        decisionNumber: 1,
      },
    ]);
    renderWorkspace("/review?state=verified");
    const detail = await openFact("asthma");
    expect(within(detail).queryByRole("button", { name: "Verify" })).toBeNull();
    expect(within(detail).queryByRole("button", { name: "Correct…" })).toBeNull();
    expect(within(detail).queryByRole("button", { name: "Reject…" })).toBeNull();
    expect(within(detail).getByText("Verified")).toBeVisible();

    await userEvent.click(within(detail).getByRole("button", { name: "Reopen" }));
    expect(await screen.findByText("Reopened. It is unverified again.")).toBeVisible();
    expect(fake.requests[0]?.body).toMatchObject({
      decision: "reopen",
      expected_decision_number: 1,
    });
    await waitFor(() => expect(params().get("state")).toBe("unverified"));
    expect(params().get("fact")).toBe("f-5");
    await waitFor(() => expect(queueTitles()).toEqual(["asthma"]));
  });

  it("says when someone decided the fact meanwhile, keeps the fact, and lets the reviewer decide again", async () => {
    const fake = serveReview(QUEUE);
    renderWorkspace();
    const detail = await openFact("chest pain");
    fake.refuseNext = { status: 409, code: "decision_conflict" };
    await userEvent.click(within(detail).getByRole("button", { name: "Verify" }));
    expect(
      await screen.findByText(
        "This fact was decided somewhere else after you opened it. The latest version is shown.",
      ),
    ).toBeVisible();
    expect(fake.entries.get("f-4")?.fact.verification_state).toBe("unverified");
    expect(screen.queryByText("Verified.")).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Verify" }));
    expect(await screen.findByText("Verified.")).toBeVisible();
  });

  it("sends the decision number of the review item, which the fact itself does not carry", async () => {
    const asthma = fact({ id: "f-5", condition_text: "asthma", verification_state: "rejected" });
    expect("decision_number" in asthma).toBe(false);
    const fake = serveReview([{ fact: asthma, decisionNumber: 3 }]);
    renderWorkspace("/review?state=rejected");
    const detail = await openFact("asthma");
    await userEvent.click(within(detail).getByRole("button", { name: "Reopen" }));
    expect(await screen.findByText("Reopened. It is unverified again.")).toBeVisible();
    expect(fake.requests[0]?.body.expected_decision_number).toBe(3);
    expect(fake.entries.get("f-5")?.decisionNumber).toBe(4);
  });

  it("refuses a decision made from an old number, shows the fact as it now is, and decides again with the new number", async () => {
    const fake = serveReview(QUEUE);
    renderWorkspace();
    const detail = await openFact("chest pain");
    // Someone else verifies the fact after the page was opened: its number moves from none to 1.
    const entry = fake.entries.get("f-4");
    if (!entry) throw new Error("the fake has no f-4");
    entry.fact = { ...entry.fact, verification_state: "verified" };
    entry.decisionNumber = 1;

    await userEvent.click(within(detail).getByRole("button", { name: "Verify" }));
    expect(
      await screen.findByText(
        "This fact was decided somewhere else after you opened it. The latest version is shown.",
      ),
    ).toBeVisible();
    // The number the page held (none) was refused by the server's own rule, and nothing changed.
    expect(fake.requests[0]?.body.expected_decision_number).toBeNull();
    expect(entry.decisions).toEqual([]);

    // The refreshed item brings the fact as it is, and the number to send now.
    const reopen = await screen.findByRole("button", { name: "Reopen" });
    await userEvent.click(reopen);
    expect(await screen.findByText("Reopened. It is unverified again.")).toBeVisible();
    expect(fake.requests[1]?.body).toMatchObject({
      decision: "reopen",
      expected_decision_number: 1,
    });
    expect(entry.decisionNumber).toBe(2);
    expect(entry.fact.verification_state).toBe("unverified");
  });

  it("says why a decision was refused when the server says the move is not possible", async () => {
    const fake = serveReview(QUEUE);
    renderWorkspace();
    const detail = await openFact("chest pain");
    fake.refuseNext = { status: 409, code: "invalid_transition" };
    await userEvent.click(within(detail).getByRole("button", { name: "Verify" }));
    expect(
      await screen.findByText("That decision is not possible for the fact as it is now."),
    ).toBeVisible();
  });
});

describe("ReviewWorkspace: the keyboard", () => {
  async function ready(fake: FakeReview | undefined = undefined) {
    const served = fake ?? serveReview(QUEUE);
    renderWorkspace();
    await openFact("chest pain");
    return served;
  }

  it("moves between facts with J and K", async () => {
    await ready();
    await userEvent.keyboard("j");
    await openFact("type 2 diabetes mellitus");
    expect(params().get("fact")).toBe("f-1");
    await userEvent.keyboard("k");
    await openFact("chest pain");
    expect(params().get("fact")).toBe("f-4");
  });

  it("verifies with V, opens the forms with C and R, and reopens with O", async () => {
    const fake = await ready();
    await userEvent.keyboard("r");
    expect(await screen.findByRole("textbox", { name: /Reason/ })).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    await userEvent.keyboard("c");
    expect(await screen.findByRole("heading", { name: "Correct this fact" })).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(fake.requests).toEqual([]);

    await userEvent.keyboard("v");
    expect(await screen.findByText("Verified.")).toBeVisible();
    expect(fake.requests[0]?.body.decision).toBe("verify");

    // O reopens a decided fact: open it from the verified list.
    await chooseState("Verified");
    await openFact("chest pain");
    await userEvent.keyboard("o");
    expect(await screen.findByText("Reopened. It is unverified again.")).toBeVisible();
    expect(fake.requests[1]?.body.decision).toBe("reopen");
  });

  it("does nothing while a text field is being typed in", async () => {
    const fake = await ready();
    await userEvent.keyboard("r");
    const reason = await screen.findByRole("textbox", { name: /Reason/ });
    await userEvent.type(reason, "vjkcro");
    expect(reason).toHaveValue("vjkcro");
    expect(fake.requests).toEqual([]);
    expect(params().get("fact")).toBe("f-4");
  });

  it("does nothing with a modifier held, and works on a Thai keyboard layout", async () => {
    const fake = await ready();
    await userEvent.keyboard("{Control>}v{/Control}{Meta>}v{/Meta}{Alt>}v{/Alt}");
    expect(fake.requests).toEqual([]);

    // The physical key counts, not the character it types.
    fireEvent.keyDown(document.body, { key: "อ", code: "KeyV" });
    expect(await screen.findByText("Verified.")).toBeVisible();
    expect(fake.requests).toHaveLength(1);
  });

  it("ignores keys that mean nothing right now", async () => {
    const fake = await ready();
    await userEvent.keyboard("o"); // an unverified fact cannot be reopened
    await userEvent.keyboard("k"); // there is nothing before the first fact
    expect(fake.requests).toEqual([]);
    expect(params().get("fact")).toBe("f-4");
  });

  it("offers no decision by keyboard on a decided fact, only reopening", async () => {
    const fake = serveReview([
      {
        fact: fact({ id: "f-5", condition_text: "asthma", verification_state: "verified" }),
        decisionNumber: 1,
      },
    ]);
    renderWorkspace("/review?state=verified");
    await openFact("asthma");
    await userEvent.keyboard("vcr");
    expect(fake.requests).toEqual([]);
    expect(screen.queryByRole("heading", { name: "Correct this fact" })).toBeNull();
    expect(screen.queryByRole("textbox", { name: /Reason/ })).toBeNull();
  });

  it("lists the shortcuts where a reviewer can find them", async () => {
    await ready();
    const help = screen.getByText("Keyboard shortcuts");
    await userEvent.click(help);
    expect(screen.getByText("They work when no text field is selected.")).toBeVisible();
    for (const key of ["J", "K", "V", "C", "R", "O"]) {
      expect(screen.getByText(key, { selector: "kbd" })).toBeInTheDocument();
    }
  });
});

describe("ReviewWorkspace: accessibility and language", () => {
  it("has no accessibility violations with a fact open, and with a form open", async () => {
    serveReview(QUEUE);
    const { container } = renderWorkspace();
    const detail = await openFact("chest pain");
    await screen.findByText("Nobody has decided this fact yet.");
    await expectNoAxeViolations(container);

    await userEvent.click(within(detail).getByRole("button", { name: "Correct…" }));
    await screen.findByRole("heading", { name: "Correct this fact" });
    await expectNoAxeViolations(container);
  });

  it("moves focus to the heading of the fact the reviewer chose", async () => {
    serveReview(QUEUE);
    renderWorkspace();
    await openFact("chest pain");
    await userEvent.click(within(queueList()).getByRole("button", { name: /type 2 diabetes/ }));
    await openFact("type 2 diabetes mellitus");
    expect(
      screen.getByRole("heading", { level: 2, name: "type 2 diabetes mellitus" }),
    ).toHaveFocus();
  });

  it("names the prompt in Thai too, as the project already words it", async () => {
    serveReview(QUEUE);
    await setLanguage("th");
    renderWorkspace();
    await screen.findByRole("article");
    const prompt = screen.getByText("พรอมต์", { selector: "dt" });
    expect(prompt.nextElementSibling).toHaveTextContent("extract_facts เวอร์ชัน 1");
  });

  it("is available in Thai", async () => {
    serveReview(QUEUE);
    await setLanguage("th");
    renderWorkspace();
    expect(await screen.findByRole("button", { name: "ยืนยัน" })).toBeVisible();
    expect(screen.getByRole("button", { name: "ปฏิเสธ…" })).toBeVisible();
    expect(screen.getByRole("group", { name: "แสดง" })).toBeVisible();
  });
});
