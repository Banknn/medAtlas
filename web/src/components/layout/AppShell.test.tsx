import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { renderWithProviders } from "@/core/test/render";
import { AppShell } from "./AppShell";

function renderShell() {
  return renderWithProviders(
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<h1>Page content</h1>} />
      </Route>
    </Routes>,
  );
}

describe("AppShell", () => {
  it("provides landmarks, a skip link, and the page content", async () => {
    const { container } = renderShell();
    expect(screen.getByRole("banner")).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Primary" })).toBeInTheDocument();
    expect(screen.getByRole("main")).toHaveTextContent("Page content");
    expect(screen.getByRole("contentinfo")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveAttribute(
      "href",
      "#main",
    );
    await expectNoAxeViolations(container);
  });

  it("marks the current page in the navigation", () => {
    renderShell();
    expect(screen.getByRole("link", { name: "System status" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("states on every page that this is a research tool and not for clinical use", () => {
    renderShell();
    expect(screen.getByRole("contentinfo")).toHaveTextContent(/research platform/i);
    expect(screen.getByRole("contentinfo")).toHaveTextContent(/not a clinical tool/i);
  });
});
