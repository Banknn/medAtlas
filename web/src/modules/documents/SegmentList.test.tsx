import { render, screen, within } from "@testing-library/react";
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

  describe("a segment named by a link from a search", () => {
    beforeEach(() => {
      Element.prototype.scrollIntoView = vi.fn();
    });

    const SEGMENTS = [
      segment({ id: "1", ordinal: 1, path: "p1", text: "top" }),
      segment({ id: "2", ordinal: 2, path: "s1/p2", parent_id: "x", text: "the one searched for" }),
    ];

    it("brings it into view, moves focus to it, and says why it is marked in words", () => {
      render(<SegmentList segments={SEGMENTS} focusPath="s1/p2" />);
      const target = screen.getByText("the one searched for").parentElement as HTMLElement;
      expect(target).toHaveAttribute("data-focused", "true");
      expect(target).toHaveAttribute("id", "segment-s1/p2");
      expect(target).toHaveFocus();
      expect(Element.prototype.scrollIntoView).toHaveBeenCalledOnce();
      expect(within(target).getByText("Found by your search")).toBeInTheDocument();
      // Only that one segment is marked.
      expect(screen.getAllByText("Found by your search")).toHaveLength(1);
      expect(screen.getByText("top").parentElement).not.toHaveAttribute("data-focused");
    });

    it("keeps the label, the location, and the text as the three items of the segment's own grid", () => {
      // The stylesheet places these items by class (the label above the text, the location level with
      // it). An extra or a missing item would put the text in the narrow location column, which is
      // how a passage once came out squeezed; jsdom computes no layout, so the browser check
      // measures the width, and this keeps the structure the stylesheet relies on.
      render(<SegmentList segments={SEGMENTS} focusPath="s1/p2" />);
      const target = screen.getByText("the one searched for").parentElement as HTMLElement;
      const [location, label, text, ...rest] = Array.from(target.children);
      expect(rest).toEqual([]);
      expect(location).toHaveAttribute("aria-hidden", "true");
      expect(location).toHaveTextContent("s1/p2");
      expect(label).toHaveTextContent("Found by your search");
      expect(text).toHaveTextContent("the one searched for");
      expect(text?.tagName).toBe("P");
      // A segment that is not named has only its location and its text.
      const other = screen.getByText("top").parentElement as HTMLElement;
      expect(Array.from(other.children)).toHaveLength(2);
    });

    it("does nothing, and invents nothing, when the segment is not there", () => {
      render(<SegmentList segments={SEGMENTS} focusPath="s9/p9" />);
      expect(screen.queryByText("Found by your search")).not.toBeInTheDocument();
      expect(Element.prototype.scrollIntoView).not.toHaveBeenCalled();
    });

    it("moves to it once it appears among segments loaded later", () => {
      const { rerender } = render(
        <SegmentList segments={SEGMENTS.slice(0, 1)} focusPath="s1/p2" />,
      );
      expect(Element.prototype.scrollIntoView).not.toHaveBeenCalled();
      rerender(<SegmentList segments={SEGMENTS} focusPath="s1/p2" />);
      expect(Element.prototype.scrollIntoView).toHaveBeenCalledOnce();
      expect(screen.getByText("the one searched for").parentElement).toHaveFocus();
    });
  });
});
