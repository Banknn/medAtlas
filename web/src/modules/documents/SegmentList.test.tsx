import { render, screen } from "@testing-library/react";
import { segment } from "@/core/test/fixtures";
import { SegmentList } from "./SegmentList";

describe("SegmentList", () => {
  it("makes a heading of each section, one level deeper for each level of nesting, never past six", () => {
    render(
      <SegmentList
        segments={[
          segment({ id: "1", kind: "section", ordinal: 1, path: "s1", text: "Level one" }),
          segment({ id: "2", kind: "section", ordinal: 2, path: "s1/s1", text: "Level two" }),
          segment({ id: "3", kind: "section", ordinal: 3, path: "s1/s1/s1", text: "Level three" }),
          segment({
            id: "4",
            kind: "section",
            ordinal: 4,
            path: "s1/s1/s1/s1",
            text: "Level four",
          }),
          segment({
            id: "5",
            kind: "section",
            ordinal: 5,
            path: "s1/s1/s1/s1/s1",
            text: "Level five",
          }),
          segment({
            id: "6",
            kind: "section",
            ordinal: 6,
            path: "s1/s1/s1/s1/s1/s1",
            text: "Level six",
          }),
        ]}
      />,
    );
    // The page's own headings are levels 1 and 2, so a document's sections start at level 3.
    const levels = [
      "Level one",
      "Level two",
      "Level three",
      "Level four",
      "Level five",
      "Level six",
    ].map((name) => Number(screen.getByRole("heading", { name }).tagName.slice(1)));
    expect(levels).toEqual([3, 4, 5, 6, 6, 6]);
  });

  it("shows each segment's location for sighted people but does not read it out", () => {
    render(<SegmentList segments={[segment({ path: "s2/p3" })]} />);
    const location = screen.getByText("s2/p3");
    expect(location).toHaveAttribute("aria-hidden", "true");
  });

  it("indents by depth", () => {
    render(
      <SegmentList
        segments={[
          segment({ id: "1", ordinal: 1, path: "p1", text: "top" }),
          segment({ id: "2", ordinal: 2, path: "s1/p1", parent_id: "x", text: "nested" }),
        ]}
      />,
    );
    expect(screen.getByText("top").parentElement?.style.getPropertyValue("--depth")).toBe("0");
    expect(screen.getByText("nested").parentElement?.style.getPropertyValue("--depth")).toBe("1");
  });
});
