import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { renderWithProviders } from "@/core/test/render";
import { API_ORIGIN, server } from "@/core/test/server";
import { HealthPanel } from "./HealthPanel";

const HEALTH_URL = `${API_ORIGIN}/api/v1/health`;
const report = (status: "ok" | "unavailable", migrations: "ok" | "failed" = "ok") => ({
  status,
  version: "0.1.0",
  checked_at: "2026-10-01T04:29:06Z",
  checks: [
    { name: "database", status: "ok" },
    { name: "migrations", status: migrations },
  ],
});

describe("HealthPanel", () => {
  it("shows a loading state while the request is in flight", () => {
    server.use(http.get(HEALTH_URL, () => new Promise(() => undefined)));
    renderWithProviders(<HealthPanel />);
    expect(screen.getByRole("status")).toHaveTextContent("Checking system status…");
  });

  it("shows the checks when the service is available", async () => {
    server.use(http.get(HEALTH_URL, () => HttpResponse.json(report("ok"))));
    const { container } = renderWithProviders(<HealthPanel />);

    expect(
      await screen.findByRole("heading", { name: "The service is available" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Database connection")).toBeInTheDocument();
    expect(screen.getByText("Database schema is up to date")).toBeInTheDocument();
    expect(screen.getAllByText("OK").length).toBeGreaterThanOrEqual(3);
    expect(screen.getByText("0.1.0")).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("shows which check failed when the API answers 503", async () => {
    server.use(
      http.get(HEALTH_URL, () =>
        HttpResponse.json(report("unavailable", "failed"), { status: 503 }),
      ),
    );
    renderWithProviders(<HealthPanel />);

    expect(
      await screen.findByRole("heading", { name: "The service is not fully available" }),
    ).toBeInTheDocument();
    // once in the overall summary, once on the failing check
    expect(screen.getAllByText("Failed")).toHaveLength(2);
    // The failure is conveyed in text, not by colour alone.
    expect(screen.getAllByText("OK").length).toBeGreaterThanOrEqual(1);
  });

  it("shows an error with retry when the server cannot be reached, and recovers", async () => {
    server.use(http.get(HEALTH_URL, () => HttpResponse.error()));
    renderWithProviders(<HealthPanel />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Cannot reach the server");

    server.use(http.get(HEALTH_URL, () => HttpResponse.json(report("ok"))));
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(
      await screen.findByRole("heading", { name: "The service is available" }),
    ).toBeInTheDocument();
  });

  it("treats a non-JSON error such as a proxy failure as an error, not a report", async () => {
    server.use(http.get(HEALTH_URL, () => new HttpResponse("Bad Gateway", { status: 502 })));
    renderWithProviders(<HealthPanel />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Cannot reach the server");
  });

  it("refreshes on request", async () => {
    let calls = 0;
    server.use(
      http.get(HEALTH_URL, () => {
        calls += 1;
        return HttpResponse.json(report("ok"));
      }),
    );
    renderWithProviders(<HealthPanel />);
    await screen.findByRole("heading", { name: "The service is available" });
    await userEvent.click(screen.getByRole("button", { name: "Refresh" }));
    await screen.findByRole("button", { name: "Refresh" });
    expect(calls).toBe(2);
  });
});
