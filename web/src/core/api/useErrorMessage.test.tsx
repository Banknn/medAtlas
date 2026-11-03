import { renderHook } from "@testing-library/react";
import { setLanguage } from "@/core/i18n";
import { problem } from "@/core/test/fixtures";
import { ProblemError } from "./problem";
import { useErrorMessage } from "./useErrorMessage";

/** The three codes of semantic search (ADR-0025 P-13b, P-13e, P-13f). */
const SEMANTIC_CODES = ["operators_not_supported", "phrase_not_embeddable", "embedder_unavailable"];

function messageFor(code: string): string {
  const { result } = renderHook(() => useErrorMessage());
  return result.current(new ProblemError(problem(422, code)));
}

describe("useErrorMessage for the codes of semantic search", () => {
  it.each(SEMANTIC_CODES)("has its own message for %s in English", async (code) => {
    await setLanguage("en");
    const message = messageFor(code);
    expect(message).not.toBe("");
    expect(message).not.toBe(messageFor("a_code_nobody_knows"));
  });

  it.each(SEMANTIC_CODES)("has its own message for %s in Thai", async (code) => {
    await setLanguage("th");
    const thai = messageFor(code);
    expect(thai).not.toBe(messageFor("a_code_nobody_knows"));
    await setLanguage("en");
    expect(thai).not.toBe(messageFor(code));
  });

  it("names what to change in general words, and has no place to repeat a phrase", async () => {
    await setLanguage("en");
    expect(messageFor("operators_not_supported")).toMatch(/quotation marks/);
    expect(messageFor("phrase_not_embeddable")).toMatch(/test-only embedder/);
  });
});
