import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// In development the browser talks only to this dev server, which proxies /api to the backend.
// That keeps the app same-origin, so the API needs no CORS configuration.
const apiTarget = process.env.MEDATLAS_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: { port: 5173, strictPort: true, proxy: { "/api": apiTarget } },
  preview: { port: 4173, strictPort: true, proxy: { "/api": apiTarget } },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/core/test/setup.ts"],
    css: false,
    // Node's fetch needs absolute URLs; tests intercept this origin with MSW.
    env: { VITE_API_BASE_URL: "http://api.test" },
  },
});
