import { render, screen } from "@testing-library/react";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { CertaintyIndicator, ProvenanceBadges } from "./ProvenanceBadges";

describe("ProvenanceBadges", () => {
  it("shows origin, verification, and certainty as three separate, named things", () => {
    render(<ProvenanceBadges origin="ai_extracted" verification="unverified" certainty="hedged" />);
    expect(screen.getByText("AI-extracted")).toBeInTheDocument();
    expect(screen.getByText("Unverified")).toBeInTheDocument();
    expect(screen.getByText("Hedged")).toBeInTheDocument();
    // Each says what it is, for a screen reader, before its value.
    expect(screen.getByText("Origin:", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("Verification:", { exact: false })).toBeInTheDocument();
    expect(screen.getByText("Certainty in the document:", { exact: false })).toBeInTheDocument();
  });

  it.each([
    ["stated", "Stated"],
    ["hedged", "Hedged"],
    ["unknown", "Unclear"],
  ] as const)("says %s as %s, in words and not colour alone", (certainty, label) => {
    const { container } = render(<CertaintyIndicator certainty={certainty} />);
    expect(screen.getByText(label)).toBeInTheDocument();
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });

  it("never offers a verified state: nothing here can be checked by anyone yet", () => {
    render(<ProvenanceBadges origin="ai_extracted" verification="unverified" certainty="stated" />);
    expect(screen.queryByText(/^verified$/i)).not.toBeInTheDocument();
  });

  it("follows the UI language", async () => {
    await setLanguage("th");
    render(<ProvenanceBadges origin="ai_extracted" verification="unverified" certainty="hedged" />);
    expect(screen.getByText("สกัดโดย AI")).toBeInTheDocument();
    expect(screen.getByText("ยังไม่ได้ตรวจสอบ")).toBeInTheDocument();
    expect(screen.getByText("ไม่แน่ใจ")).toBeInTheDocument();
  });

  it("has no accessibility violations", async () => {
    const { container } = render(
      <ProvenanceBadges origin="ai_extracted" verification="unverified" certainty="unknown" />,
    );
    await expectNoAxeViolations(container);
  });
});
