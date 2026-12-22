import { cn } from "./cn";
import { forwardRef } from "react";
import type { InputHTMLAttributes } from "react";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  invalid?: boolean;
}

/** The one look of a text field, shared by `Input`, `PasswordInput`, `Select`,
 * `Textarea` and `Combobox`: on `surface` with a 1px `edge` ring (inset, no border, no
 * shadow: DESIGN.md), a 2px ring in the `focus` color when focused (the
 * global focus color, drawn inside), `danger-edge` when invalid. Every color
 * is a theme role, so dark mode needs nothing extra. */
export function fieldClasses(invalid?: boolean, className?: string): string {
  return cn(
    "block w-full rounded-sm border-0 px-3 py-1.5",
    "bg-surface text-foreground ring-1 ring-inset ring-edge",
    "placeholder:text-faint",
    "focus:outline-none focus:ring-2 focus:ring-inset focus:ring-focus",
    "disabled:opacity-50 disabled:cursor-not-allowed",
    "sm:text-sm sm:leading-6",
    invalid && "ring-danger-edge focus:ring-danger-edge",
    className,
  );
}

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { className, invalid, ...rest },
  ref,
) {
  return <input ref={ref} {...rest} aria-invalid={invalid || undefined} className={fieldClasses(invalid, className)} />;
});
