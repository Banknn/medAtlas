import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import {
  eventFact,
  fact,
  factEvidence,
  medicationFact,
  observationFact,
  procedureFact,
  temporal,
} from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { FactItem } from "./FactItem";

function renderFact(overrides: Parameters<typeof fact>[0] = {}) {
  return renderWithProviders(
    <ul>
      <FactItem fact={fact(overrides)} />
    </ul>,
  );
}

describe("FactItem", () => {
  it("shows the condition, what the document says about it, its three provenance badges, and the quote", () => {
    renderFact();
    expect(screen.getByText("type 2 diabetes mellitus", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText("Affirmed · About the subject · Current")).toBeInTheDocument();
    expect(screen.getByText("AI-extracted")).toBeInTheDocument();
    expect(screen.getByText("Unverified")).toBeInTheDocument();
    expect(screen.getByText("Stated")).toBeInTheDocument();
    const quote = screen.getByText("type 2 diabetes mellitus", { selector: "q" });
    expect(quote.closest("p")).toHaveTextContent("From the document:");
  });

  it("says a negated, family, past, hedged statement in those words", () => {
    renderFact({
      condition_text: "breast cancer",
      polarity: "negated",
      experiencer: "family_member",
      modality: "historical",
      certainty: "hedged",
    });
    expect(screen.getByText("Negated · About a family member · Past")).toBeInTheDocument();
    expect(screen.getByText("Hedged")).toBeInTheDocument();
  });

  it.each([
    ["planned", "Planned"],
    ["hypothetical", "Hypothetical"],
  ] as const)("says a %s condition as %s", (modality, word) => {
    renderFact({ modality });
    expect(screen.getByText(new RegExp(`· ${word}$`))).toBeInTheDocument();
  });

  it("keeps the source and how the fact was found one step away, and opens them on request", async () => {
    const { container } = renderFact();
    const toggle = screen.getByText("View source");
    expect(container.querySelector("details")).not.toHaveAttribute("open");

    await userEvent.click(toggle);

    expect(container.querySelector("details")).toHaveAttribute("open");
    expect(screen.getByText("Hide source")).toBeInTheDocument();
    expect(container.querySelector("mark")).toHaveTextContent("type 2 diabetes mellitus");
    expect(screen.getByText("Location p1")).toBeInTheDocument();
    const details = within(container.querySelector("dl") as HTMLElement);
    expect(details.getByText("extract_conditions 1")).toBeInTheDocument();
    expect(details.getByText("replay · recorded-model-1")).toBeInTheDocument();
    // What each label means, in plain words.
    expect(screen.getByText("A model proposed this from the document text.")).toBeInTheDocument();
    expect(screen.getByText("No person has checked it.")).toBeInTheDocument();
    expect(screen.getByText("The document states it plainly.")).toBeInTheDocument();
  });

  it("does not show a prompt: the facts page has none to give, and nothing is made up", async () => {
    const { container } = renderFact();
    await userEvent.click(screen.getByText("View source"));
    expect(container.querySelector("dl")).not.toHaveTextContent("Prompt");
    expect(screen.queryByText("Prompt", { selector: "dt" })).not.toBeInTheDocument();
  });

  it("can be reached with the keyboard", async () => {
    // Opening it with Enter or Space is the browser's own behaviour for <summary>, which jsdom
    // does not imitate; that part is checked in a real browser (docs/milestones/M5a.md).
    renderFact();
    await userEvent.tab();
    expect(screen.getByText("View source").closest("summary")).toHaveFocus();
  });

  it("says how many extractions found it when more than one did", async () => {
    renderFact({
      evidence: [factEvidence(), factEvidence({ id: "e-2", processing_run_id: "x-2" })],
    });
    await userEvent.click(screen.getByText("View source"));
    expect(screen.getByText("Found by 2 extractions")).toBeInTheDocument();
  });

  it("shows each place the same words were found, and says how many places there are", async () => {
    const { container } = renderFact({
      evidence: [
        factEvidence(),
        factEvidence({
          id: "e-2",
          segment_id: "seg-2",
          segment_path: "p2",
          segment_text: "Again, the patient has type 2 diabetes mellitus today.",
          start_offset: 24,
          end_offset: 48,
        }),
      ],
    });
    await userEvent.click(screen.getByText("View source"));
    expect(screen.getByText("Found in 2 places in this version")).toBeInTheDocument();
    expect(screen.getByText("Location p1")).toBeInTheDocument();
    expect(screen.getByText("Location p2")).toBeInTheDocument();
    expect(container.querySelectorAll("mark")).toHaveLength(2);
    // Two places, one extraction: it was found once, in two places.
    expect(screen.queryByText(/Found by/)).not.toBeInTheDocument();
  });

  it("counts a place found by two extractions once, and says two extractions found it", async () => {
    const { container } = renderFact({
      evidence: [factEvidence(), factEvidence({ id: "e-2", processing_run_id: "x-2" })],
    });
    await userEvent.click(screen.getByText("View source"));
    expect(container.querySelectorAll("figure")).toHaveLength(1);
    expect(screen.getByText("Found by 2 extractions")).toBeInTheDocument();
    expect(screen.queryByText(/Found in/)).not.toBeInTheDocument();
  });

  it("does not claim a model or a time it was not given", async () => {
    renderFact({
      producer: {
        run_id: "x-1",
        component_name: "extract_conditions",
        component_version: "1",
        provider: null,
        model: null,
        finished_at: null,
      },
    });
    await userEvent.click(screen.getByText("View source"));
    expect(screen.queryByText("Model")).not.toBeInTheDocument();
    expect(screen.queryByText("Extracted")).not.toBeInTheDocument();
  });

  it("offers no way to verify, correct, or reject it", () => {
    renderFact();
    expect(screen.queryByRole("button")).not.toBeInTheDocument(); // the summary is not a button role
    expect(screen.queryByText(/verify|confirm|correct|reject/i)).not.toBeInTheDocument();
  });

  it("shows document words as text, never as markup", () => {
    const { container } = renderFact({
      condition_text: "<img src=x onerror=alert(1)>",
      evidence: [factEvidence({ quote: "<script>bad()</script>" })],
    });
    expect(container.querySelector("img, script")).toBeNull();
    expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
  });

  it("is shown in Thai", async () => {
    await setLanguage("th");
    renderFact({ polarity: "negated", modality: "historical" });
    expect(screen.getByText("ปฏิเสธว่าไม่มี · เกี่ยวกับบุคคลนี้ · ในอดีต")).toBeInTheDocument();
    expect(screen.getByText("ดูต้นฉบับ")).toBeInTheDocument();
    expect(screen.getByText("ยังไม่ได้ตรวจสอบ")).toBeInTheDocument();
  });

  it("has no accessibility violations, closed or open", async () => {
    const { container } = renderFact();
    await expectNoAxeViolations(container);
    await userEvent.click(screen.getByText("View source"));
    await expectNoAxeViolations(container);
  });
});

describe("FactItem: an observation", () => {
  function renderObservation(overrides: Parameters<typeof observationFact>[0] = {}) {
    return renderWithProviders(
      <ul>
        <FactItem fact={observationFact(overrides)} />
      </ul>,
    );
  }

  it("shows the name, the value and unit as written, and what the document states beside them", () => {
    renderObservation();
    expect(screen.getByText("Observation")).toBeInTheDocument();
    expect(screen.getByText("Haemoglobin", { selector: "p" })).toBeInTheDocument();
    const value = screen.getByText("118").closest("p");
    expect(value).toHaveTextContent("118");
    expect(value).toHaveTextContent("g/L");
    expect(screen.getByText("Reference range as stated").nextElementSibling).toHaveTextContent(
      "120 - 155",
    );
    expect(screen.getByText("Flag as stated").nextElementSibling).toHaveTextContent("Low");
  });

  it("shows a value that is not a number exactly as the document writes it", () => {
    renderObservation({
      name: "Blood pressure",
      value_text: "148/92",
      value_numeric: null,
      unit: "mmHg",
      reference_range: null,
      flag: null,
    });
    expect(screen.getByText("148/92")).toBeInTheDocument();
    expect(screen.queryByText("Reference range as stated")).not.toBeInTheDocument();
    expect(screen.queryByText("Flag as stated")).not.toBeInTheDocument();
  });

  it("shows a value with no unit without inventing one", () => {
    renderObservation({ name: "Blood cultures", value_text: "no growth", unit: null });
    expect(screen.getByText("no growth")).toBeInTheDocument();
    expect(screen.queryByText("Unit as written")).not.toBeInTheDocument();
  });

  it("shows when it was measured, and keeps the three provenance labels", () => {
    renderObservation();
    expect(screen.getByText("Mar 4, 2024")).toBeInTheDocument();
    expect(screen.getByText("AI-extracted")).toBeInTheDocument();
    expect(screen.getByText("Unverified")).toBeInTheDocument();
    expect(screen.getByText("Stated")).toBeInTheDocument();
  });

  it("shows where the time is stated, as its own passage, when the source is opened", async () => {
    const { container } = renderObservation();
    await userEvent.click(screen.getByText("View source"));
    expect(screen.getByText("Where the time is stated")).toBeInTheDocument();
    const marks = [...container.querySelectorAll("mark")].map((m) => m.textContent);
    expect(marks).toContain("Haemoglobin 118 g/L 120 - 155 Low");
    expect(marks).toContain("Collected 2024-03-04");
    // The quote shown under "From the document" is the fact's own, never the time's.
    expect(
      screen.getByText("Haemoglobin 118 g/L 120 - 155 Low", { selector: "q" }),
    ).toBeInTheDocument();
  });

  it("counts places and extractions only from what supports the fact, not from its time", async () => {
    renderObservation();
    await userEvent.click(screen.getByText("View source"));
    expect(screen.queryByText(/Found in \d+ places/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Found by \d+ extractions/)).not.toBeInTheDocument();
  });

  it("shows no time passage when the document gave no time", async () => {
    renderObservation({
      temporal: temporal({
        basis: "not_stated",
        certainty: "unknown",
        phrase: null,
        phrase_evidence_id: null,
        start: null,
        end: null,
        precision: null,
      }),
      evidence: [observationFact().evidence[0] as ReturnType<typeof factEvidence>],
    });
    await userEvent.click(screen.getByText("View source"));
    expect(screen.queryByText("Where the time is stated")).not.toBeInTheDocument();
  });

  it("has no accessibility violations", async () => {
    const { container } = renderObservation();
    await expectNoAxeViolations(container);
  });

  it("reads in Thai", async () => {
    await setLanguage("th");
    renderObservation();
    expect(screen.getByText("ผลการวัดหรือการตรวจ")).toBeInTheDocument();
    expect(screen.getByText("ช่วงอ้างอิงตามที่ระบุ")).toBeInTheDocument();
  });
});

describe("FactItem: a medication statement", () => {
  function renderMedication(overrides: Parameters<typeof medicationFact>[0] = {}) {
    return renderWithProviders(
      <ul>
        <FactItem fact={medicationFact(overrides)} />
      </ul>,
    );
  }

  it("says it is not an order, and shows dose, route, frequency, and status as stated", () => {
    renderMedication();
    expect(screen.getByText("Medication statement")).toBeInTheDocument();
    expect(screen.getByText("Not an order.")).toBeInTheDocument();
    expect(screen.getByText("Dose as stated").nextElementSibling).toHaveTextContent("500 mg");
    expect(screen.getByText("Route as stated").nextElementSibling).toHaveTextContent("orally");
    expect(screen.getByText("Frequency as stated").nextElementSibling).toHaveTextContent(
      "twice daily",
    );
    expect(screen.getByText("Use as stated").nextElementSibling).toHaveTextContent(
      "Taking, from the words “resumed”",
    );
  });

  it("says the document does not say whether a medicine is taken, instead of guessing", () => {
    renderMedication({ status: null, status_text: null });
    expect(screen.getByText("Use as stated").nextElementSibling).toHaveTextContent(
      "The document does not say whether it is being taken",
    );
    expect(screen.queryByText(/Taking|Stopped|Planned/)).not.toBeInTheDocument();
  });

  it.each([
    ["stopped", "Stopped, from the words “held”", "held"],
    ["planned", "Planned, from the words “to start”", "to start"],
  ] as const)("says a %s medicine in those words", (status, shown, words) => {
    renderMedication({ status, status_text: words });
    expect(screen.getByText(shown)).toBeInTheDocument();
  });

  it("leaves out a dose, route, or frequency the document does not give", () => {
    renderMedication({ dose: null, route: null, frequency: null });
    expect(screen.queryByText("Dose as stated")).not.toBeInTheDocument();
    expect(screen.queryByText("Route as stated")).not.toBeInTheDocument();
    expect(screen.queryByText("Frequency as stated")).not.toBeInTheDocument();
  });

  it("offers nothing to order, change, or calculate", () => {
    renderMedication();
    expect(
      screen.queryByRole("button", { name: /order|prescribe|dose|convert|calculate/i }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("spinbutton")).not.toBeInTheDocument();
  });

  it("says a negated statement is negated, in the same words as for a condition", () => {
    renderMedication({ polarity: "negated", status: "taking", status_text: "taking" });
    expect(screen.getByText("Negated · About the subject · Current")).toBeInTheDocument();
  });

  it("has no accessibility violations", async () => {
    const { container } = renderMedication();
    await expectNoAxeViolations(container);
  });

  it("reads in Thai", async () => {
    await setLanguage("th");
    renderMedication();
    expect(screen.getByText("ข้อความเกี่ยวกับยา")).toBeInTheDocument();
    expect(screen.getByText("ไม่ใช่คำสั่งใช้ยา.")).toBeInTheDocument();
  });
});

describe("FactItem: after a person has decided", () => {
  it.each([
    [
      "verified",
      "Verified",
      "A reviewer confirmed it against the document. That does not mean it is true.",
    ],
    ["corrected", "Corrected", "A reviewer corrected it. The model’s original is kept."],
    [
      "rejected",
      "Rejected",
      "A reviewer rejected it. It is kept for the record and left out of the usual lists.",
    ],
  ] as const)(
    "says a %s fact is %s, keeps it labelled AI-extracted, and explains the word",
    async (state, word, meaning) => {
      renderFact({ verification_state: state });
      expect(screen.getByText(word)).toBeInTheDocument();
      expect(screen.queryByText("Unverified")).not.toBeInTheDocument();
      // Verifying never turns an AI suggestion into something else: its origin stays visible.
      expect(screen.getByText("AI-extracted")).toBeInTheDocument();
      await userEvent.click(screen.getByText("View source"));
      expect(screen.getByText(meaning)).toBeInTheDocument();
    },
  );

  it("says when a reviewer corrected the fact and which revision this is", () => {
    renderFact({ verification_state: "corrected", revision_number: 2 });
    expect(
      screen.getByText(
        /Revision 2\. A reviewer corrected this fact\. What it said when the model found it/,
      ),
    ).toBeInTheDocument();
  });

  it("does not claim a correction for a fact nobody has corrected", () => {
    renderFact({ verification_state: "verified" });
    expect(screen.queryByText(/A reviewer corrected this fact/)).not.toBeInTheDocument();
  });

  it("links to where the fact is reviewed, in the state it is in", () => {
    renderFact({ id: "f-8", verification_state: "rejected" });
    expect(screen.getByRole("link", { name: "Review this fact" })).toHaveAttribute(
      "href",
      "/review?fact=f-8&state=rejected",
    );
  });

  it("has no accessibility violations for a decided fact", async () => {
    const { container } = renderFact({ verification_state: "corrected", revision_number: 2 });
    await expectNoAxeViolations(container);
  });
});

describe("FactItem: a procedure and an event", () => {
  it("shows a procedure in the document's words, with its kind, assertion, and time to its precision", () => {
    renderWithProviders(
      <ul>
        <FactItem fact={procedureFact()} />
      </ul>,
    );
    expect(screen.getByText("Procedure", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText("Appendectomy", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText("Affirmed · About the subject · Past")).toBeInTheDocument();
    // A year is a year, never a made-up day.
    expect(screen.getByText("1989")).toBeInTheDocument();
    expect(screen.getByText("AI-extracted")).toBeInTheDocument();
    expect(screen.getByText("Unverified")).toBeInTheDocument();
  });

  it("says a planned procedure is not an order, and says nothing of the kind for one that was done", () => {
    const { unmount } = renderWithProviders(
      <ul>
        <FactItem fact={procedureFact({ modality: "planned" })} />
      </ul>,
    );
    expect(screen.getByText(/Not an order/)).toBeInTheDocument();
    expect(
      screen.getByText(/does not order, schedule, or recommend any procedure/),
    ).toBeInTheDocument();
    unmount();
    renderWithProviders(
      <ul>
        <FactItem fact={procedureFact({ modality: "actual" })} />
      </ul>,
    );
    expect(screen.queryByText(/Not an order/)).toBeNull();
  });

  it("shows an event with the date the document gives it and the words it came from", async () => {
    const user = userEvent.setup();
    renderWithProviders(
      <ul>
        <FactItem fact={eventFact()} />
      </ul>,
    );
    expect(screen.getByText("Event", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText("Admitted", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText("Admitted: 2024-03-04", { selector: "q" })).toBeInTheDocument();
    await user.click(screen.getByText("View source"));
    expect(screen.getByText("Where the time is stated")).toBeInTheDocument();
  });

  it("keeps unresolved words as written, and does not turn them into a date", () => {
    renderWithProviders(
      <ul>
        <FactItem
          fact={eventFact({
            temporal: temporal({
              basis: "unresolved",
              phrase: "after the surgery",
              start: null,
              end: null,
              precision: null,
            }),
          })}
        />
      </ul>,
    );
    expect(screen.getByText(/after the surgery/)).toBeInTheDocument();
  });

  it("reads in Thai", async () => {
    await setLanguage("th");
    renderWithProviders(
      <ul>
        <FactItem fact={procedureFact()} />
      </ul>,
    );
    expect(screen.getByText("หัตถการ", { selector: "p" })).toBeInTheDocument();
  });
});
