import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterAll, afterEach } from "vitest";
import { initI18n } from "../i18n";
import { server } from "./server";

initI18n();

// Started at module level, not in beforeAll: the API client captures `fetch` when its module loads,
// which happens before any beforeAll hook runs, and MSW must have patched `fetch` by then.
// Any request a test did not explicitly mock is an error, so tests never silently hit the network.
server.listen({ onUnhandledFrame: "error" });

afterEach(() => {
  cleanup();
  server.resetHandlers();
});
afterAll(() => server.close());
