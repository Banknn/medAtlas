import { splitAtCodePoints } from "./codePoints";

describe("splitAtCodePoints", () => {
  it("splits plain text around the range", () => {
    expect(splitAtCodePoints("The patient has asthma.", 16, 22)).toEqual({
      before: "The patient has ",
      match: "asthma",
      after: ".",
    });
  });

  it("counts Thai characters one by one, as the backend does", () => {
    const text = "ผู้ป่วยเป็นโรคหอบหืด";
    const start = Array.from("ผู้ป่วยเป็น").length;
    const split = splitAtCodePoints(text, start, Array.from(text).length);
    expect(split.match).toBe("โรคหอบหืด");
    expect(split.before + split.match + split.after).toBe(text);
  });

  it("counts a character outside the basic plane as one, though JavaScript counts it as two", () => {
    const text = "😀 fever 😀 cough";
    expect(text.length).not.toBe(Array.from(text).length); // the two units differ in this text
    const start = Array.from("😀 fever 😀 ").length;
    expect(splitAtCodePoints(text, start, start + 5).match).toBe("cough");
    // Cutting by UTF-16 units would have landed two characters early.
    expect(text.slice(start, start + 5)).not.toBe("cough");
  });

  it("clamps a range that does not fit the text instead of failing", () => {
    expect(splitAtCodePoints("short", 3, 99)).toEqual({ before: "sho", match: "rt", after: "" });
    expect(splitAtCodePoints("short", 50, 60)).toEqual({ before: "short", match: "", after: "" });
    expect(splitAtCodePoints("short", -4, 2)).toEqual({ before: "", match: "sh", after: "ort" });
    expect(splitAtCodePoints("short", 4, 2)).toEqual({ before: "shor", match: "", after: "t" });
  });

  it("handles an empty text", () => {
    expect(splitAtCodePoints("", 0, 0)).toEqual({ before: "", match: "", after: "" });
  });
});
