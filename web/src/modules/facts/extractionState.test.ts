import { extractionRun, failedRun, queuedRun } from "@/core/test/fixtures";
import { extractionState } from "./extractionState";

describe("extractionState", () => {
  it("has nothing for a version that was never extracted", () => {
    expect(extractionState([])).toEqual({
      latest: undefined,
      latestSucceeded: undefined,
      active: false,
    });
  });

  it("takes the first run as the latest and the first success as the current result", () => {
    const retry = queuedRun({ id: "x-3", stage: "extract", attempt: 2 });
    const failed = failedRun({ id: "x-2", stage: "extract" });
    const done = extractionRun({ id: "x-1" });
    const state = extractionState([retry, failed, done]);
    expect(state.latest?.id).toBe("x-3");
    expect(state.latestSucceeded?.id).toBe("x-1");
    expect(state.active).toBe(true);
  });

  it("is not active once every run has finished, even if the last one failed", () => {
    expect(extractionState([failedRun({ id: "x-2" }), extractionRun()]).active).toBe(false);
  });

  it("counts a running run as active", () => {
    expect(extractionState([extractionRun({ status: "running", finished_at: null })]).active).toBe(
      true,
    );
  });
});
