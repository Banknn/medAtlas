import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import i18n from "i18next";
import { afterAll, afterEach } from "vitest";
import { initI18n } from "../i18n";
import { server } from "./server";

// The app defaults to Thai; tests run in English unless a test switches the language itself.
initI18n("en");

// Started at module level, not in beforeAll: the API client captures `fetch` when its module loads,
// which happens before any beforeAll hook runs, and MSW must have patched `fetch` by then.
// Any request a test did not explicitly mock is an error, so tests never silently hit the network.
server.listen({ onUnhandledFrame: "error" });

afterEach(async () => {
  cleanup();
  server.resetHandlers();
  // Undo anything a test did to the language, so tests cannot affect each other.
  await i18n.changeLanguage("en");
  window.localStorage.clear();
});
afterAll(() => server.close());
