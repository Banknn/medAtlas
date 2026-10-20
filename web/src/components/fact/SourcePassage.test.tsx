import { render, screen } from "@testing-library/react";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { factEvidence } from "@/core/test/fixtures";
import { SourcePassage } from "./SourcePassage";

describe("SourcePassage", () => {
  it("marks exactly the cited words inside the paragraph, and says where they are", () => {
    const { container } = render(<SourcePassage evidence={factEvidence()} />);
    const mark = container.querySelector("mark");
    expect(mark).toHaveTextContent("type 2 diabetes mellitus");
    expect(container.querySelector("p")).toHaveTextContent(
      "The patient has type 2 diabetes mellitus and no chest pain.",
    );
    expect(screen.getByText("Location p1")).toBeInTheDocument();
  });

  it("marks the right words in text where a character outside the basic plane comes first", () => {
    const text = "😀 note. Patient has asthma.";
    const start = Array.from("😀 note. Patient has ").length;
    const { container } = render(
      <SourcePassage
        evidence={factEvidence({
          segment_text: text,
          start_offset: start,
          end_offset: start + 6,
          quote: "asthma",
        })}
      />,
    );
    expect(container.querySelector("mark")).toHaveTextContent("asthma");
  });

  it("marks Thai text and lets it set its own direction", () => {
    const text = "ผู้ป่วยเป็นโรคหอบหืด";
    const start = Array.from("ผู้ป่วยเป็น").length;
    const { container } = render(
      <SourcePassage
        evidence={factEvidence({
          segment_text: text,
          start_offset: start,
          end_offset: Array.from(text).length,
          quote: "โรคหอบหืด",
        })}
      />,
    );
    expect(container.querySelector("mark")).toHaveTextContent("โรคหอบหืด");
    expect(container.querySelector("p")).toHaveAttribute("dir", "auto");
  });

  it("shows document text as text, never as markup", () => {
    const text = "<img src=x onerror=alert(1)> asthma <script>bad()</script>";
    const start = text.indexOf("asthma");
    const { container } = render(
      <SourcePassage
        evidence={factEvidence({
          segment_text: text,
          start_offset: start,
          end_offset: start + 6,
          quote: "asthma",
        })}
      />,
    );
    expect(container.querySelector("img, script")).toBeNull();
    expect(container.querySelector("p")?.textContent).toBe(text);
  });

  it("shows the paragraph unmarked, not an error, if the offsets do not fit", () => {
    const { container } = render(
      <SourcePassage evidence={factEvidence({ start_offset: 500, end_offset: 520 })} />,
    );
    expect(container.querySelector("mark")).toBeNull();
    expect(container.querySelector("p")).toHaveTextContent(
      "The patient has type 2 diabetes mellitus and no chest pain.",
    );
  });

  it("has no accessibility violations", async () => {
    const { container } = render(<SourcePassage evidence={factEvidence()} />);
    await expectNoAxeViolations(container);
  });
});
