import type { ReactNode } from "react";

import { cn } from "./cn";

/** The buttons that end a form or dialog, with an optional note (why the main
 * action is off, or what went wrong). Wide: the note on the left, buttons on
 * the right. On a phone: the note on its own line, then the buttons stacked
 * full width with the main action on top (it comes last in the markup, as on
 * a wide screen it sits last on the right). */
export function FormActions({
  note,
  children,
  className,
}: {
  note?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col gap-3 sm:flex-row sm:items-center", className)}>
      {note && <div className="min-w-0 text-sm sm:mr-auto">{note}</div>}
      {/* The buttons keep their width (a long note wraps instead of them). */}
      <div className="flex flex-col-reverse gap-2 sm:ml-auto sm:shrink-0 sm:flex-row sm:gap-3">{children}</div>
    </div>
  );
}
