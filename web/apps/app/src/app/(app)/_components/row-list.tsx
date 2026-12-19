"use client";

import type { ReactNode } from "react";
import { XMarkIcon } from "@heroicons/react/16/solid";
import { cn } from "@magpie/ui";

import { REMOVE_ICON_BUTTON } from "@/app/_lib/icon-button";

/** The parts every list inside a form shares (Extract's fields, a delivery
 * step's rows, a webhook's headers; DESIGN.md, "A list inside a step"): the
 * list's heading with its note, one framed list like a table with its column
 * names in its first row on a wide screen, a row per entry with its two boxes
 * side by side from `sm` (stacked on a phone, the second under the first) and
 * its ×, and adding one as its last row. Their classes are in
 * `src/app/_lib/row-list.ts`; a named row's name is a step's `NameCell`. */

/** A list's heading and the one line under it: what a row's parts mean
 * (`hint`, said once above the list, not under it, where a long list would
 * put it far away), or the list's own error in its place. An `action` on the
 * whole list (a signal's Refresh columns) sits at the right of the two,
 * centred on them. The group is named by the heading and described by that
 * line. */
export function ListGroup({
  id,
  heading,
  hint,
  error,
  action,
  children,
}: {
  /** The heading's id; the line under it is `${id}-note`. */
  id: string;
  heading: string;
  hint?: string;
  error?: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  const noteId = `${id}-note`;
  const note = error ?? hint;
  const head = (
    <>
      <p id={id} className="text-sm font-medium text-foreground">
        {heading}
      </p>
      {error ? (
        <p id={noteId} role="alert" className="text-xs text-danger">
          {error}
        </p>
      ) : hint ? (
        <p id={noteId} className="text-xs text-muted">
          {hint}
        </p>
      ) : null}
    </>
  );
  return (
    <div role="group" aria-labelledby={id} aria-describedby={note ? noteId : undefined} className="space-y-1.5">
      {action ? (
        <div className="flex items-center justify-between gap-3 pb-1">
          <div className="min-w-0 space-y-1.5">{head}</div>
          <div className="shrink-0">{action}</div>
        </div>
      ) : (
        head
      )}
      {children}
    </div>
  );
}

/** The column names, the list's first row from `sm` (on a phone each box is
 * named for a screen reader and the heads are hidden). */
export function ColumnHeads({ grid, first, second }: { grid: string; first: string; second: string }) {
  return (
    <div aria-hidden className={cn(grid, "hidden rounded-t-sm border-b border-hairline bg-wash text-xs text-muted sm:grid")}>
      <span className="px-3 py-1.5">{first}</span>
      <span className="border-l border-hairline px-3 py-1.5">{second}</span>
    </div>
  );
}

/** A row's ×, always shown (faint until hovered), last on a wide screen and
 * beside the first box on a phone; none where the row can't go (`onRemove`
 * null). `className` lines it up with the row's first box. */
export function RemoveCell({
  label,
  describedBy,
  onRemove,
  className,
  buttonClassName,
}: {
  /** Its name for a screen reader ("Remove field 2"). */
  label: string;
  /** What the row is about, read with it (a row's source). */
  describedBy?: string;
  onRemove: (() => void) | null;
  className?: string;
  buttonClassName?: string;
}) {
  return (
    <div className={cn("col-start-2 row-start-1 flex items-start justify-center sm:col-start-3", className)}>
      {onRemove && (
        <button
          type="button"
          aria-label={label}
          aria-describedby={describedBy}
          onClick={onRemove}
          className={cn(REMOVE_ICON_BUTTON, buttonClassName)}
        >
          <XMarkIcon aria-hidden className="size-4" />
        </button>
      )}
    </div>
  );
}
