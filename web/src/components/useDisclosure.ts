import { useId, useRef, useState } from "react";

/**
 * The state behind a button that shows and hides a panel (the WAI-ARIA disclosure pattern). Spread
 * `buttonProps` on the button and `panelProps` on the panel. Opening moves focus into the panel, so a
 * keyboard or screen-reader user lands on the first field instead of having to look for it.
 */
export function useDisclosure(initiallyOpen = false) {
  const [open, setOpen] = useState(initiallyOpen);
  const panelId = useId();
  const panel = useRef<HTMLElement | null>(null);

  function toggle() {
    const opening = !open;
    setOpen(opening);
    if (opening) {
      // Wait for the panel to be shown, then focus its first control.
      requestAnimationFrame(() => {
        panel.current
          ?.querySelector<HTMLElement>(
            "input:not([disabled]), select:not([disabled]), textarea, button",
          )
          ?.focus();
      });
    }
  }

  return {
    open,
    buttonProps: { "aria-expanded": open, "aria-controls": panelId, onClick: toggle },
    panelProps: {
      id: panelId,
      hidden: !open,
      ref: (element: HTMLElement | null) => {
        panel.current = element;
      },
    },
  };
}
