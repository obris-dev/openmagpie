import { cn } from "./cn";
import { forwardRef } from "react";
import type { InputHTMLAttributes } from "react";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  invalid?: boolean;
}

/** The one look of a text field, shared by `Input`, `Select` and `Textarea`:
 * ring-inset (no border), subtle shadow, a 2-ring brand focus, red when
 * invalid. Background flips for dark mode. */
export function fieldClasses(invalid?: boolean, className?: string): string {
  return cn(
    "block w-full rounded-sm border-0 px-3 py-1.5 shadow-sm",
    "bg-paper text-ink ring-1 ring-inset ring-ink/15",
    "placeholder:text-ink/40",
    "focus:outline-none focus:ring-2 focus:ring-inset focus:ring-signal",
    "disabled:opacity-50 disabled:cursor-not-allowed",
    "sm:text-sm sm:leading-6",
    "dark:bg-ink-soft dark:text-paper dark:ring-paper/20 dark:placeholder:text-paper/40",
    invalid && "ring-red-500 focus:ring-red-500 dark:ring-red-500",
    className,
  );
}

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { className, invalid, ...rest },
  ref,
) {
  return <input ref={ref} {...rest} aria-invalid={invalid || undefined} className={fieldClasses(invalid, className)} />;
});
