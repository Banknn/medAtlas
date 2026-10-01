import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { HttpResponse, http } from "msw";
import { createMemoryRouter, RouterProvider } from "react-router";
import { createQueryClient } from "@/core/query/queryClient";
import { API_ORIGIN, server } from "@/core/test/server";
import { routes } from "./routes";

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  return render(
    <QueryClientProvider client={createQueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

describe("routes", () => {
  it("renders the system status page at /", async () => {
    server.use(
      http.get(`${API_ORIGIN}/api/v1/health`, () =>
        HttpResponse.json({
          status: "ok",
          version: "0.1.0",
          checked_at: "2026-10-01T04:29:06Z",
          checks: [],
        }),
      ),
    );
    renderAt("/");
    expect(screen.getByRole("heading", { level: 1, name: "System status" })).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: "The service is available" }),
    ).toBeInTheDocument();
  });

  it("renders a not-found page with a way back for unknown URLs", () => {
    renderAt("/no/such/page");
    expect(screen.getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to system status" })).toHaveAttribute("href", "/");
  });

  it("offers the UI states preview in development builds", () => {
    renderAt("/dev/states");
    expect(
      screen.getByRole("heading", { level: 1, name: "UI states (development only)" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Nothing here yet" })).toBeInTheDocument();
  });
});
