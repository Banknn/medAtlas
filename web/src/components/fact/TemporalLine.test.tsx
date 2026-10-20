import { render, screen } from "@testing-library/react";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { temporal } from "@/core/test/fixtures";
import { TemporalLine } from "./TemporalLine";

function renderTime(overrides: Parameters<typeof temporal>[0] = {}) {
  return render(<TemporalLine temporal={temporal(overrides)} />);
}

const NOT_STATED = {
  basis: "not_stated" as const,
  certainty: "unknown" as const,
  phrase: null,
  phrase_evidence_id: null,
  start: null,
  end: null,
  precision: null,
};

describe("TemporalLine", () => {
  it("shows a stated date to its precision, with the words the document used", () => {
    renderTime();
    expect(screen.getByText("Mar 4, 2024")).toBeInTheDocument();
    expect(
      screen.getByText("Date words, as the model gave them: “2024-03-04”"),
    ).toBeInTheDocument();
    expect(screen.getByText(/When:/)).toBeInTheDocument();
  });

  it("shows a year as a year and a month as a month, never a made-up day", () => {
    const { rerender } = renderTime({
      phrase: "in 2023",
      start: { value: "2023", precision: "year" },
      end: { value: "2023", precision: "year" },
      precision: "year",
    });
    expect(screen.getByText("2023")).toBeInTheDocument();
    expect(screen.queryByText(/Jan/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Dec/)).not.toBeInTheDocument();

    rerender(
      <TemporalLine
        temporal={temporal({
          phrase: "March 2024",
          start: { value: "2024-03", precision: "month" },
          end: { value: "2024-03", precision: "month" },
          precision: "month",
        })}
      />,
    );
    expect(screen.getByText("March 2024")).toBeInTheDocument();
    expect(screen.queryByText(/Mar 1/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Mar 31/)).not.toBeInTheDocument();
  });

  it("shows a span as a start and an end", () => {
    renderTime({
      basis: "relative_to_document_date",
      phrase: "two weeks ago",
      start: { value: "2024-03-04", precision: "day" },
      end: { value: "2024-03-10", precision: "day" },
      anchor: { value: "2024-03-18", precision: "day" },
    });
    expect(screen.getByText("Mar 4, 2024 to Mar 10, 2024")).toBeInTheDocument();
  });

  it("says how a relative time was worked out: from which words and which recorded date", () => {
    renderTime({
      basis: "relative_to_document_date",
      phrase: "two weeks ago",
      start: { value: "2024-03-04", precision: "day" },
      end: { value: "2024-03-10", precision: "day" },
      anchor: { value: "2024-03-18", precision: "day" },
    });
    expect(
      screen.getByText("Worked out from “two weeks ago” and the document date Mar 18, 2024"),
    ).toBeInTheDocument();
  });

  it("shows a start with no end as 'from', not as an invented end", () => {
    renderTime({
      phrase: "since 2019",
      start: { value: "2019", precision: "year" },
      end: null,
      precision: "year",
    });
    expect(screen.getByText("From 2019, no end stated")).toBeInTheDocument();
  });

  it("says the document gave no time, without a date", () => {
    renderTime(NOT_STATED);
    expect(screen.getByText("Not stated in the document")).toBeInTheDocument();
    expect(screen.queryByText(/as the model gave them/)).not.toBeInTheDocument();
  });

  it("shows the words, and says they could not be turned into a date, when they could not", () => {
    renderTime({
      basis: "unresolved",
      phrase: "two weeks ago",
      start: null,
      end: null,
      precision: null,
    });
    expect(
      screen.getByText(
        "The model gave the time words “two weeks ago”, which MedAtlas could not turn into a date",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Worked out from/)).not.toBeInTheDocument();
  });

  it("keeps 'not stated' and 'could not be resolved' apart", () => {
    const { rerender } = renderTime(NOT_STATED);
    const notStated = document.body.textContent;
    rerender(
      <TemporalLine
        temporal={temporal({
          basis: "unresolved",
          phrase: "last spring",
          start: null,
          end: null,
          precision: null,
        })}
      />,
    );
    expect(document.body.textContent).not.toBe(notStated);
    expect(screen.getByText(/last spring/)).toBeInTheDocument();
  });

  it("says when the document is unsure of a time, or does not make it clear", () => {
    const { rerender } = renderTime({ certainty: "hedged" });
    expect(screen.getByText("The document is unsure of this time")).toBeInTheDocument();
    rerender(<TemporalLine temporal={temporal({ certainty: "unknown" })} />);
    expect(screen.getByText("The document does not make this time clear")).toBeInTheDocument();
  });

  it("says nothing about doubt when the time is not placed at all", () => {
    renderTime({ ...NOT_STATED, certainty: "unknown" });
    expect(screen.queryByText(/unsure|does not make this time clear/)).not.toBeInTheDocument();
  });

  it("has no accessibility violations in any situation", async () => {
    const { container, rerender } = renderTime({ certainty: "hedged" });
    await expectNoAxeViolations(container);
    rerender(<TemporalLine temporal={temporal(NOT_STATED)} />);
    await expectNoAxeViolations(container);
    rerender(
      <TemporalLine
        temporal={temporal({
          basis: "unresolved",
          phrase: "x",
          start: null,
          end: null,
          precision: null,
        })}
      />,
    );
    await expectNoAxeViolations(container);
  });

  it("reads in Thai", async () => {
    await setLanguage("th");
    renderTime();
    expect(screen.getByText(/เมื่อ:/)).toBeInTheDocument();
    expect(screen.getByText("คำบอกวันที่ตามที่โมเดลให้มา: “2024-03-04”")).toBeInTheDocument();
  });
});
