import { useEffect, useRef } from "react";

export type Shortcut = "next" | "previous" | "verify" | "correct" | "reject" | "reopen";

/** The physical keys (not the characters they type, so they work on a Thai keyboard layout too). */
const KEYS: Record<string, Shortcut> = {
  KeyJ: "next",
  KeyK: "previous",
  KeyV: "verify",
  KeyC: "correct",
  KeyR: "reject",
  KeyO: "reopen",
};

function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return (
    target.isContentEditable ||
    target.tagName === "INPUT" ||
    target.tagName === "TEXTAREA" ||
    target.tagName === "SELECT"
  );
}

/**
 * Single-key shortcuts for the review workspace, for a reviewer who goes through many facts. They
 * are only a shortcut: every action also has a button. They do nothing while a text field is
 * focused, with a modifier held, or while an input method is composing, and an action that is not
 * available right now (no handler) is ignored.
 */
export function useReviewShortcuts(handlers: Partial<Record<Shortcut, () => void>>): void {
  // The latest handlers, read when a key is pressed, so the listener is added once and never stale.
  const latest = useRef(handlers);
  latest.current = handlers;

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.defaultPrevented || event.isComposing) return;
      if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
      if (isTyping(event.target)) return;
      const shortcut = KEYS[event.code];
      const handler = shortcut ? latest.current[shortcut] : undefined;
      if (!handler) return;
      event.preventDefault();
      handler();
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, []);
}
