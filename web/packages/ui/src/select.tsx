import { forwardRef } from "react";
import type { SelectHTMLAttributes } from "react";

import { fieldClasses } from "./input";

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  invalid?: boolean;
}

/** A native `<select>` in the field look: the platform's own menu (keyboard,
 * screen readers, mobile pickers) with the app's ring and radius. */
export const Select = forwardRef<HTMLSelectElement, SelectProps>(function Select(
  { className, invalid, ...rest },
  ref,
) {
  return (
    <select ref={ref} {...rest} aria-invalid={invalid || undefined} className={fieldClasses(invalid, className)} />
  );
});
