import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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

  it("links to every section of the app, in the primary navigation", () => {
    renderShell();
    const nav = screen.getByRole("navigation", { name: "Primary" });
    expect(within(nav).getByRole("link", { name: "Documents" })).toHaveAttribute(
      "href",
      "/documents",
    );
    expect(within(nav).getByRole("link", { name: "Subjects" })).toHaveAttribute(
      "href",
      "/subjects",
    );
    expect(within(nav).getByRole("link", { name: "Review" })).toHaveAttribute("href", "/review");
    expect(within(nav).getByRole("link", { name: "Terminology" })).toHaveAttribute(
      "href",
      "/terminology",
    );
    expect(within(nav).getByRole("link", { name: "Synthetic data" })).toHaveAttribute(
      "href",
      "/synthetic",
    );
    expect(within(nav).getByRole("link", { name: "Data health" })).toHaveAttribute(
      "href",
      "/data-health",
    );
    expect(within(nav).getByRole("link", { name: "System status" })).toHaveAttribute("href", "/");
  });

  it("always shows that only synthetic data belongs in this system, in the header", () => {
    renderShell();
    expect(screen.getByRole("banner")).toHaveTextContent("Synthetic data only");
  });

  it("states on every page that this is a research tool and not for clinical use", () => {
    renderShell();
    expect(screen.getByRole("contentinfo")).toHaveTextContent(/research platform/i);
    expect(screen.getByRole("contentinfo")).toHaveTextContent(/not a clinical tool/i);
  });

  describe("menu on narrow screens", () => {
    it("has a Menu button that says whether the menu is open", async () => {
      renderShell();
      const button = screen.getByRole("button", { name: "Menu" });
      expect(button).toHaveAttribute("aria-expanded", "false");
      expect(button).toHaveAttribute("aria-controls", "primary-menu");

      await userEvent.click(button);
      expect(button).toHaveAttribute("aria-expanded", "true");
      await userEvent.click(button);
      expect(button).toHaveAttribute("aria-expanded", "false");
    });

    it("closes on Escape and gives focus back to the button", async () => {
      renderShell();
      const button = screen.getByRole("button", { name: "Menu" });
      await userEvent.click(button);
      await userEvent.keyboard("{Escape}");
      expect(button).toHaveAttribute("aria-expanded", "false");
      expect(button).toHaveFocus();
    });

    it("closes when a destination is chosen", async () => {
      renderShell();
      const button = screen.getByRole("button", { name: "Menu" });
      await userEvent.click(button);
      await userEvent.click(screen.getByRole("link", { name: "Subjects" }));
      expect(button).toHaveAttribute("aria-expanded", "false");
    });
  });

  describe("language switch", () => {
    it("offers Thai and English, and says which one is showing", () => {
      renderShell();
      const group = screen.getByRole("group", { name: "Language" });
      const thai = within(group).getByRole("button", { name: /^TH/ });
      const english = within(group).getByRole("button", { name: /^EN/ });
      expect(english).toHaveAttribute("aria-pressed", "true"); // the tests run in English
      expect(thai).toHaveAttribute("aria-pressed", "false");
    });

    it("names each language in itself, and the name includes what is on screen", () => {
      renderShell();
      const group = screen.getByRole("group", { name: "Language" });
      expect(within(group).getByRole("button", { name: "TH ภาษาไทย" })).toBeInTheDocument();
      expect(within(group).getByRole("button", { name: "EN English" })).toBeInTheDocument();
    });

    it("switches the whole shell to Thai and back, updating the page language", async () => {
      renderShell();
      const group = screen.getByRole("group", { name: "Language" });

      await userEvent.click(within(group).getByRole("button", { name: /^TH/ }));
      const nav = await screen.findByRole("navigation", { name: "เมนูหลัก" });
      expect(within(nav).getByRole("link", { name: "เอกสาร" })).toHaveAttribute(
        "href",
        "/documents",
      );
      expect(within(nav).getByRole("link", { name: "บุคคล" })).toBeInTheDocument();
      expect(within(nav).getByRole("link", { name: "ศัพท์และรหัส" })).toBeInTheDocument();
      expect(within(nav).getByRole("link", { name: "ข้อมูลสังเคราะห์" })).toHaveAttribute(
        "href",
        "/synthetic",
      );
      expect(within(nav).getByRole("link", { name: "สถานะระบบ" })).toBeInTheDocument();
      expect(screen.getByRole("banner")).toHaveTextContent("ข้อมูลสังเคราะห์เท่านั้น");
      expect(screen.getByRole("contentinfo")).toHaveTextContent("ไม่ใช่เครื่องมือทางคลินิก");
      expect(screen.getByRole("group", { name: "ภาษา" })).toBeInTheDocument();
      expect(within(group).getByRole("button", { name: /^TH/ })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
      expect(document.documentElement.lang).toBe("th");

      await userEvent.click(within(group).getByRole("button", { name: /^EN/ }));
      await waitFor(() =>
        expect(screen.getByRole("navigation", { name: "Primary" })).toBeInTheDocument(),
      );
      expect(screen.getByRole("link", { name: "Documents" })).toBeInTheDocument();
      expect(document.documentElement.lang).toBe("en");
    });

    it("remembers the choice for the next visit", async () => {
      renderShell();
      await userEvent.click(screen.getByRole("button", { name: /^TH/ }));
      await screen.findByRole("navigation", { name: "เมนูหลัก" });
      expect(window.localStorage.getItem("medatlas.language")).toBe("th");
    });

    it("keeps the shell accessible in Thai", async () => {
      const { container } = renderShell();
      await userEvent.click(screen.getByRole("button", { name: /^TH/ }));
      await screen.findByRole("navigation", { name: "เมนูหลัก" });
      await expectNoAxeViolations(container);
    });
  });
});
