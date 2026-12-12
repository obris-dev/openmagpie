import { cn } from "./cn";
import type { ReactNode } from "react";

export interface FormFieldProps {
  label: string;
  htmlFor: string;
  hint?: string;
  /** A box that can be left empty: a muted "Optional" after the label.
   * Required fields aren't marked (they say "Required" when Save finds them
   * empty), nor are ones with a default (they always have a value). */
  optional?: boolean;
  error?: string;
  children: ReactNode;
  className?: string;
}

export function FormField({
  label,
  htmlFor,
  hint,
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
      {error ? (
        <p className="text-xs text-danger" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p className="text-xs text-muted">{hint}</p>
      ) : null}
    </div>
  );
}
