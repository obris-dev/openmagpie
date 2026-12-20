import type { ReactNode } from "react";

import { cn } from "./cn";

/** The buttons that end a form or dialog. A `note` (why an action is off, a
 * refusal of the whole record, a status) sits on its own line above the
 * buttons, never beside one. The button row holds only buttons: a
 * `secondary` action ("Send a test", "Check key") on the left, then the
 * form's own (Cancel, then the main action) on the right. On a phone the
 * row stacks full width: the secondary action, then the main action, then
 * Cancel (the main action comes last in the markup, as on a wide screen it
 * sits last on the right). The note's line is always there, out of sight
 * while empty, so words put in it later are read out (a status as it comes;
 * an error is the caller's `role="alert"`). */
export function FormActions({
  note,
  secondary,
  children,
  className,
}: {
  note?: ReactNode;
  secondary?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col gap-3", className)}>
      <div aria-live="polite" className={note ? "min-w-0 text-sm" : "sr-only"}>
        {note}
      </div>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-3">
        {secondary && <div className="flex flex-col gap-2 sm:mr-auto sm:flex-row sm:gap-3">{secondary}</div>}
        {/* The buttons keep their width. */}
        <div className="flex flex-col-reverse gap-2 sm:ml-auto sm:shrink-0 sm:flex-row sm:gap-3">{children}</div>
      </div>
    </div>
  );
}
