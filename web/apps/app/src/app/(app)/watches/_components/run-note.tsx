"use client";

import { RelativeTime } from "@magpie/ui";

import type { RunNote } from "../_lib/steps";
import { RunValues } from "./named-list";

/** A run's one-line note as words, extract's values, or a moment ahead
 * ("Sending in 24m", "Retrying in 4m: <error>"; once due, "Sending now",
 * the exact time on hover). Shared by a run's row and its drawer. */
export function RunNoteText({ note, className }: { note: RunNote; className?: string }) {
  if (typeof note === "string") {
    return note ? <p className={className}>{note}</p> : null;
  }
  if ("values" in note) return <RunValues values={note.values} />;
  return (
    <p className={className}>
      {note.lead} <RelativeTime iso={note.at} pastLabel="now" />
      {note.rest && `: ${note.rest}`}
    </p>
  );
}
