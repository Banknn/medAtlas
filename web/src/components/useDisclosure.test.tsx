import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "@/core/test/render";
import { useDisclosure } from "./useDisclosure";

function Harness() {
  const disclosure = useDisclosure();
  return (
    <div>
      <button type="button" {...disclosure.buttonProps}>
        Show form
      </button>
      <section {...disclosure.panelProps} aria-label="Form panel">
        <input aria-label="First field" />
        <button type="button">Second control</button>
      </section>
    </div>
  );
}

describe("useDisclosure", () => {
  it("keeps the panel hidden until its button is pressed, and says so", () => {
    renderWithProviders(<Harness />);
    const button = screen.getByRole("button", { name: "Show form" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("region", { name: "Form panel" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("First field")).not.toBeVisible();
  });

  it("shows the panel, tells assistive technology it is open, and ties the button to the panel", async () => {
    renderWithProviders(<Harness />);
    const button = screen.getByRole("button", { name: "Show form" });
    await userEvent.click(button);

    const panel = screen.getByRole("region", { name: "Form panel" });
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(button).toHaveAttribute("aria-controls", panel.id);
    expect(screen.getByLabelText("First field")).toBeVisible();
  });

  it("moves focus to the first control when it opens, so nobody has to look for it", async () => {
    renderWithProviders(<Harness />);
    await userEvent.click(screen.getByRole("button", { name: "Show form" }));
    await waitFor(() => expect(screen.getByLabelText("First field")).toHaveFocus());
  });

  it("hides the panel again on a second press", async () => {
    renderWithProviders(<Harness />);
    const button = screen.getByRole("button", { name: "Show form" });
    await userEvent.click(button);
    await userEvent.click(button);
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("region", { name: "Form panel" })).not.toBeInTheDocument();
  });
});
