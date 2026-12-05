import { forwardRef } from "react";
import type { TextareaHTMLAttributes } from "react";

import { fieldClasses } from "./input";

export interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  invalid?: boolean;
}

/** A multi-line field in the field look (a paste of sources, a note). */
export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(function Textarea(
  { className, invalid, ...rest },
  ref,
) {
  return (
    <textarea ref={ref} {...rest} aria-invalid={invalid || undefined} className={fieldClasses(invalid, className)} />
  );
});
