import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { fact, factEvidence } from "@/core/test/fixtures";
import { FactItem } from "./FactItem";

function renderFact(overrides: Parameters<typeof fact>[0] = {}) {
  return render(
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
