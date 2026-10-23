import { render } from "@testing-library/react";
import { Marked, splitByRanges } from "./Marked";

describe("splitByRanges", () => {
  it("cuts a text at the ranges it is given", () => {
    expect(splitByRanges("chest pain today", [{ start: 6, end: 10 }])).toEqual([
      { text: "chest ", marked: false },
      { text: "pain", marked: true },
      { text: " today", marked: false },
    ]);
  });

  it("is the whole text, unmarked, with no ranges", () => {
    expect(splitByRanges("abc", [])).toEqual([{ text: "abc", marked: false }]);
  });

  it("counts characters, not UTF-16 units", () => {
    // 😀 is one position in the API's count and two UTF-16 units in a string.
    expect(splitByRanges("😀 pain", [{ start: 2, end: 6 }])).toEqual([
      { text: "😀 ", marked: false },
      { text: "pain", marked: true },
    ]);
  });

  it("counts Thai characters as the API does (code points)", () => {
    const text = "ปวดศีรษะ มีไข้";
    const [first] = Array.from(text);
    expect(first).toBe("ป");
    const pieces = splitByRanges(text, [{ start: 0, end: 4 }]);
    expect(pieces.map((piece) => piece.text).join("")).toBe(text);
    expect(pieces[0]).toEqual({ text: Array.from(text).slice(0, 4).join(""), marked: true });
  });

  it("puts ranges in order and joins those that touch or overlap", () => {
    const pieces = splitByRanges("abcdefgh", [
      { start: 4, end: 6 },
      { start: 0, end: 2 },
      { start: 2, end: 3 },
      { start: 5, end: 7 },
    ]);
    expect(pieces).toEqual([
      { text: "abc", marked: true },
      { text: "d", marked: false },
      { text: "efg", marked: true },
      { text: "h", marked: false },
    ]);
  });

  it("clamps a range that runs past the text and drops an empty or reversed one", () => {
    expect(splitByRanges("abc", [{ start: 1, end: 99 }])).toEqual([
      { text: "a", marked: false },
      { text: "bc", marked: true },
    ]);
    expect(splitByRanges("abc", [{ start: 2, end: 2 }])).toEqual([{ text: "abc", marked: false }]);
    expect(splitByRanges("abc", [{ start: 2, end: 1 }])).toEqual([{ text: "abc", marked: false }]);
    expect(splitByRanges("abc", [{ start: -4, end: -1 }])).toEqual([
      { text: "abc", marked: false },
    ]);
  });
});

describe("Marked", () => {
  it("marks the ranges with <mark> and nothing else", () => {
    const { container } = render(<Marked text="chest pain" ranges={[{ start: 6, end: 10 }]} />);
    expect(container.querySelectorAll("mark")).toHaveLength(1);
    expect(container.querySelector("mark")).toHaveTextContent("pain");
    expect(container).toHaveTextContent("chest pain");
  });

  it("never interprets markup that came in the text", () => {
    const text = '<img src=x onerror="alert(1)"> <b>pain</b>';
    const { container } = render(<Marked text={text} ranges={[{ start: 34, end: 38 }]} />);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container).toHaveTextContent(text);
  });
});
