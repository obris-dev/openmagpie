import { cn } from "./cn";
import type { ReactNode } from "react";

export interface FormFieldProps {
  label: string;
  htmlFor: string;
  /** Muted words under the box: inline content only (it's set in a `<p>`),
   * with at most one action in it that fixes what it names. */
  hint?: ReactNode;
  /** The hint stays under an error, not replaced by it (one that explains
   * what the error is about, or offers its fix). */
  keepHint?: boolean;
  /** A box that can be left empty: a muted "Optional" after the label.
   * Required fields aren't marked (they say "Required" when Save finds them
   * empty), nor are ones with a default (they always have a value). */
  optional?: boolean;
  error?: string;
  children: ReactNode;
  className?: string;
}

/** The id of a field's message (its error, else its hint), for the box's
 * `aria-describedby`, so a screen reader reads it with the box. */
export function fieldMessageId(htmlFor: string): string {
  return `${htmlFor}-message`;
}

export function FormField({
  label,
  htmlFor,
  hint,
  keepHint = false,
  optional = false,
  error,
  children,
  className,
}: FormFieldProps) {
  return (
    <div className={cn("space-y-1.5", className)}>
      <label htmlFor={htmlFor} className="block text-sm font-medium text-foreground">
        {label}
        {/* A real space, so it's read "Instructions Optional", not as one word. */}
        {optional && (
          <>
            {" "}
            <span className="ml-0.5 font-normal text-muted">Optional</span>
          </>
        )}
      </label>
      {children}
      {error && keepHint && hint ? (
        <div id={fieldMessageId(htmlFor)} className="space-y-1">
          <p className="text-xs text-danger" role="alert">
            {error}
          </p>
          <p className="text-xs text-muted">{hint}</p>
        </div>
      ) : error ? (
        <p id={fieldMessageId(htmlFor)} className="text-xs text-danger" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p id={fieldMessageId(htmlFor)} className="text-xs text-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}
