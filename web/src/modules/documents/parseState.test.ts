import { failedRun, processingRun, queuedRun } from "@/core/test/fixtures";
import { parseState } from "./parseState";

describe("parseState", () => {
  it("knows nothing has happened to a version that has no runs", () => {
    expect(parseState([])).toEqual({
      latest: undefined,
      latestSucceeded: undefined,
      active: false,
    });
  });

  it("takes the first run, as the API sends them newest first, as the latest", () => {
    const newest = failedRun({ id: "new" });
    const older = processingRun({ id: "old" });
    const state = parseState([newest, older]);
    expect(state.latest?.id).toBe("new");
    expect(state.latestSucceeded?.id).toBe("old");
    expect(state.active).toBe(false);
  });

  it.each([
    ["queued", queuedRun()],
    ["running", processingRun({ status: "running", finished_at: null })],
  ])("is active while a run is %s", (_, run) => {
    expect(parseState([run]).active).toBe(true);
  });

  it("is not active when every run has finished, whether or not it succeeded", () => {
    expect(parseState([failedRun(), processingRun({ id: "r-2" })]).active).toBe(false);
  });

  it("has no successful parse when every run failed", () => {
    expect(
      parseState([failedRun({ id: "a" }), failedRun({ id: "b" })]).latestSucceeded,
    ).toBeUndefined();
  });
});
