import { forwardRef } from "react";
import type { InputHTMLAttributes } from "react";

import { cn } from "./cn";

export type CheckboxProps = Omit<InputHTMLAttributes<HTMLInputElement>, "type">;

/** A native checkbox in the brand color (selecting table rows, a yes/no
 * field). Pair it with a visible label or an `aria-label`. */
export const Checkbox = forwardRef<HTMLInputElement, CheckboxProps>(function Checkbox({ className, ...rest }, ref) {
  return (
    <input
      ref={ref}
      type="checkbox"
      {...rest}
      className={cn(
        "size-4 shrink-0 cursor-pointer rounded-sm border-edge accent-signal",
        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal",
        "disabled:cursor-not-allowed disabled:opacity-50",
        className,
      )}
    />
  );
});
