import { cn } from "./cn";
import type { ButtonHTMLAttributes, Ref } from "react";

export type ButtonVariant =
  | "primary"
  | "secondary"
  | "outline"
  | "ghost"
  | "danger";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  /** The button element (to focus it). */
  ref?: Ref<HTMLButtonElement>;
  variant?: ButtonVariant;
  size?: "sm" | "md" | "lg";
  /** Disable the button + leave the rendered children intact (no spinner).
   * Callers swap the label text instead (e.g. "Sign in" → "Signing in…"). */
  loading?: boolean;
  fullWidth?: boolean;
}

const base =
  "inline-flex items-center justify-center gap-1.5 cursor-pointer rounded-sm font-medium " +
  "transition-colors disabled:pointer-events-none disabled:opacity-50";

// Roles, not palette classes, so each variant reads right in both themes.
const variants: Record<ButtonVariant, string> = {
  // The one filled, brand-colored action on a page. Hover darkens a step
  // (signal-700 in dark). Shared with marketing's call to action.
  primary: "bg-signal text-paper hover:bg-signal-600 dark:hover:bg-signal-700",
  secondary: "bg-wash text-foreground hover:bg-wash-strong",
  // The default for page and section actions next to a title.
  outline: "border border-edge bg-canvas text-foreground hover:bg-wash",
  ghost: "text-foreground hover:bg-wash",
  danger: "bg-danger-fill text-white hover:bg-danger-fill-strong",
};

const sizes = {
  sm: "h-8 px-3 text-sm",
  md: "h-9 px-4 text-sm",
  lg: "h-10 px-5 text-base",
};

/** Button's classes, for an element that must look like one without being a
 * `<button>` (an in-app `next/link`, see the app's LinkButton). */
export function buttonClasses(
  { variant = "primary", size = "md", fullWidth = false }: { variant?: ButtonVariant; size?: keyof typeof sizes; fullWidth?: boolean },
  className?: string,
): string {
  return cn(base, variants[variant], sizes[size], fullWidth && "w-full", className);
}

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  fullWidth = false,
  className,
  children,
  disabled,
  ...rest
}: ButtonProps) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={buttonClasses({ variant, size, fullWidth }, className)}
    >
      {children}
    </button>
  );
}
