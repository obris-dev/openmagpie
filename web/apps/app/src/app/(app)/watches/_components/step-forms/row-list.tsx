"use client";

import type { ReactNode } from "react";
import { XMarkIcon } from "@heroicons/react/16/solid";
import { Input, cn } from "@magpie/ui";

import { REMOVE_ICON_BUTTON } from "@/app/_lib/icon-button";
import { SECOND_CELL, cell } from "../../_lib/row-list";
import { FIELD_NAME_MAX, rowKey, type NamedRow } from "../../_lib/step-forms";

/** The parts every list inside a step shares (Extract's fields, a delivery
 * step's rows, Webhook's headers; DESIGN.md, "A list inside a step"): the
 * list's heading with its note, one framed list like a table with its column
 * names in its first row on a wide screen, a row per entry with its two boxes
 * side by side from `sm` (stacked on a phone, the second under the first) and
 * its ×, and adding one as its last row. Their classes are in
 * `_lib/row-list.ts`. */

/** A list's heading and the one line under it: what a row's parts mean
 * (`hint`, said once above the list, not under it, where a long list would
 * put it far away), or the list's own error in its place. The group is named
 * by the heading and described by that line. */
export function ListGroup({
  id,
  heading,
  hint,
  error,
  children,
}: {
  /** The heading's id; the line under it is `${id}-note`. */
  id: string;
  heading: string;
  hint?: string;
  error?: string;
  children: ReactNode;
}) {
  const noteId = `${id}-note`;
  const note = error ?? hint;
  return (
    <div role="group" aria-labelledby={id} aria-describedby={note ? noteId : undefined} className="space-y-1.5">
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

/** A row's name, its second box: what it's saved as, typed as a phrase, with
 * the line under it saying the key it's saved as when that differs ("Saved
 * as company_name", GitHub's pattern: nothing changes as it's typed), or its
 * error. Medium, so the keys stand out down the column. */
export function NameCell({
  row,
  number,
  nameId,
  error,
  describedBy,
  focus,
  openFocus,
  onChange,
}: {
  row: NamedRow;
  number: number;
  nameId: string;
  error?: string;
  /** Ids read before the note (a row's source). */
  describedBy?: string;
  /** Just added: it takes the focus as it appears. */
  focus?: boolean;
  /** The drawer's first focus as it opens (a new step's first row). */
  openFocus?: boolean;
  onChange: (name: string) => void;
}) {
  const key = rowKey(row);
  const savedAs = key && key !== row.name ? key : null;
  return (
    <div className={SECOND_CELL}>
      <Input
        id={nameId}
        aria-label={`Field ${number} name`}
        aria-describedby={[describedBy, `${nameId}-note`].filter(Boolean).join(" ")}
        autoFocus={focus}
        data-autofocus={openFocus || undefined}
        maxLength={FIELD_NAME_MAX}
        // What goes in it, never a sample value: the name labels what's
        // found, it isn't something in the post.
        placeholder="What to call it"
        value={row.name}
        invalid={Boolean(error)}
        className={cell(Boolean(error), "font-medium placeholder:font-normal")}
        onChange={(event) => onChange(event.target.value)}
      />
      <p id={`${nameId}-note`} className="px-3 pb-1.5 text-xs empty:hidden max-sm:-mt-1">
        {error ? (
          <span role="alert" className="text-danger">
            {error}
          </span>
        ) : savedAs ? (
          <span className="text-muted">
            Saved as <span className="font-mono text-xs text-foreground">{savedAs}</span>
          </span>
        ) : null}
      </p>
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
