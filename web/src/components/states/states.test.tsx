import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { EmptyState } from "./EmptyState";
import { ErrorState } from "./ErrorState";
import { LoadingState } from "./LoadingState";

describe("LoadingState", () => {
  it("is announced as a status with a text label", async () => {
    const { container } = render(<LoadingState />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading…");
    await expectNoAxeViolations(container);
  });

  it("accepts a more specific label", () => {
    render(<LoadingState label="Checking system status…" />);
    expect(screen.getByRole("status")).toHaveTextContent("Checking system status…");
  });
});

describe("ErrorState", () => {
  it("is an alert that says what happened", async () => {
    const { container } = render(<ErrorState message="The API did not answer." />);
    expect(screen.getByRole("alert")).toHaveTextContent("Something went wrong");
    expect(screen.getByRole("alert")).toHaveTextContent("The API did not answer.");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("offers a retry that calls back", async () => {
    const onRetry = vi.fn();
    render(<ErrorState message="x" onRetry={onRetry} />);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });
});

describe("EmptyState", () => {
  it("explains the emptiness and offers a next step", async () => {
    const { container } = render(
      <EmptyState
        title="Nothing here"
        description="Add one to begin."
        action={<a href="/new">Add</a>}
      />,
    );
    expect(screen.getByRole("heading", { name: "Nothing here" })).toBeInTheDocument();
    expect(screen.getByText("Add one to begin.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add" })).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });
});
