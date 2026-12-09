"use client";

import { RelativeTime } from "@magpie/ui";

import type { RunNote } from "../_lib/steps";
import { RunValues } from "./named-list";

/** A run's one-line note as words, extract's values, or a moment ahead
 * ("Sending in 24m", "Retrying in 4m: <error>"; once due, "Sending now").
 * Shared by a run's row, its drawer and its journey. `oneLine` (the
 * journey) keeps extract's values to one line too: each name and value in
 * the same words, cut at the end, with no "+N more" (the step's own drawer
 * shows them all). */
export function RunNoteText({
  note,
  label,
  className,
  oneLine = false,
}: {
  note: RunNote;
  /** What the note is about (the post's title), naming extract's "+N more"
   * for a screen reader where a list of rows shows several. */
  label?: string;
  className?: string;
  oneLine?: boolean;
}) {
  if (typeof note === "string") {
    return note ? <p className={className}>{note}</p> : null;
  }
  if ("values" in note) {
    if (!oneLine) return <RunValues values={note.values} label={label} />;
    return (
      <p className={className}>
        {note.values.map((field, index) => (
          <span key={field.name}>
            {index > 0 && <span className="text-faint"> | </span>}
            <span className="text-muted">{field.name}</span>{" "}
            {field.value === null ? <span className="text-faint">not found</span> : field.value}
          </span>
        ))}
      </p>
    );
  }
  return (
    <p className={className}>
      {note.lead} <RelativeTime iso={note.at} pastLabel="now" />
      {note.rest && `: ${note.rest}`}
    </p>
  );
}
