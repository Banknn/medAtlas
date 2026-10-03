import type { ButtonHTMLAttributes, ReactNode } from "react";
import styles from "./Button.module.css";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  /**
   * `primary` is the one main action of a form or page. `secondary` is the default. `quiet` is for
   * low-emphasis actions that should not compete (for example "load more").
   */
  variant?: "primary" | "secondary" | "quiet";
  /** A decorative icon shown before the label. */
  icon?: ReactNode;
}

/** The classes of a button, for a link that should look like one (a download, for example). */
export function buttonClassName(variant: ButtonProps["variant"] = "secondary", className?: string) {
  return [styles.button, styles[variant], className].filter(Boolean).join(" ");
}

export function Button({
  className,
  type = "button",
  variant = "secondary",
  icon,
  children,
  ...rest
}: ButtonProps) {
  return (
    <button type={type} className={buttonClassName(variant, className)} {...rest}>
      {icon}
      {children}
    </button>
  );
}
