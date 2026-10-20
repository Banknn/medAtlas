import { fireEvent, render } from "@testing-library/react";
import type { Mock } from "vitest";
import { type Shortcut, useReviewShortcuts } from "./useReviewShortcuts";

function Probe({ handlers }: { handlers: Partial<Record<Shortcut, () => void>> }) {
  useReviewShortcuts(handlers);
  return (
    <div>
      <input aria-label="text" />
      <textarea aria-label="area" />
      <select aria-label="choice">
        <option>one</option>
      </select>
      <button type="button">plain</button>
    </div>
  );
}

const ALL = ["next", "previous", "verify", "correct", "reject", "reopen"] as const;
const KEY_OF: Record<Shortcut, string> = {
  next: "KeyJ",
  previous: "KeyK",
  verify: "KeyV",
  correct: "KeyC",
  reject: "KeyR",
  reopen: "KeyO",
};

function handlersFor() {
  return Object.fromEntries(ALL.map((name) => [name, vi.fn<() => void>()])) as Record<
    Shortcut,
    Mock<() => void>
  >;
}

describe("useReviewShortcuts", () => {
  it.each(ALL)("runs %s on its key and stops the browser from also acting on the key", (name) => {
    const handlers = handlersFor();
    render(<Probe handlers={handlers} />);
    const accepted = fireEvent.keyDown(document.body, { code: KEY_OF[name] });
    expect(handlers[name]).toHaveBeenCalledOnce();
    expect(accepted).toBe(false); // preventDefault was called
    for (const other of ALL.filter((candidate) => candidate !== name)) {
      expect(handlers[other]).not.toHaveBeenCalled();
    }
  });

  it("goes by the physical key, so a Thai keyboard layout works", () => {
    const handlers = handlersFor();
    render(<Probe handlers={handlers} />);
    fireEvent.keyDown(document.body, { key: "อ", code: "KeyV" });
    expect(handlers.verify).toHaveBeenCalledOnce();
  });

  it("ignores a key whose action is not available right now and leaves it to the browser", () => {
    const next = vi.fn();
    render(<Probe handlers={{ next }} />);
    const accepted = fireEvent.keyDown(document.body, { code: "KeyV" });
    expect(accepted).toBe(true); // not prevented
    expect(next).not.toHaveBeenCalled();
  });

  it.each([
    ["a text field", "text"],
    ["a text area", "area"],
    ["a choice list", "choice"],
  ])("does nothing while %s is focused", (_name, label) => {
    const handlers = handlersFor();
    const { getByLabelText } = render(<Probe handlers={handlers} />);
    fireEvent.keyDown(getByLabelText(label), { code: "KeyV" });
    expect(handlers.verify).not.toHaveBeenCalled();
  });

  it("works when a button has focus, because a button takes no text", () => {
    const handlers = handlersFor();
    const { getByRole } = render(<Probe handlers={handlers} />);
    fireEvent.keyDown(getByRole("button"), { code: "KeyJ" });
    expect(handlers.next).toHaveBeenCalledOnce();
  });

  it.each(["ctrlKey", "metaKey", "altKey", "shiftKey"])("does nothing with %s held", (modifier) => {
    const handlers = handlersFor();
    render(<Probe handlers={handlers} />);
    fireEvent.keyDown(document.body, { code: "KeyV", [modifier]: true });
    expect(handlers.verify).not.toHaveBeenCalled();
  });

  it("does nothing while an input method is composing, or when something already handled the key", () => {
    const handlers = handlersFor();
    render(<Probe handlers={handlers} />);
    fireEvent.keyDown(document.body, { code: "KeyV", isComposing: true });
    expect(handlers.verify).not.toHaveBeenCalled();

    const handled = new KeyboardEvent("keydown", { code: "KeyV", bubbles: true, cancelable: true });
    handled.preventDefault();
    document.body.dispatchEvent(handled);
    expect(handlers.verify).not.toHaveBeenCalled();
  });

  it("always runs the latest handler, without adding a second listener", () => {
    const first = vi.fn();
    const second = vi.fn();
    const { rerender, unmount } = render(<Probe handlers={{ verify: first }} />);
    rerender(<Probe handlers={{ verify: second }} />);
    fireEvent.keyDown(document.body, { code: "KeyV" });
    expect(first).not.toHaveBeenCalled();
    expect(second).toHaveBeenCalledOnce();

    unmount();
    fireEvent.keyDown(document.body, { code: "KeyV" });
    expect(second).toHaveBeenCalledOnce();
  });
});
