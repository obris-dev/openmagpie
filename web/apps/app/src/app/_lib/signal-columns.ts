/** An OpenBower signal's columns as the app shows them, wherever it does
 * (Settings | OpenBower, an OpenBower step): their type names, what an empty
 * list says, the hint, what a Refresh found, and OpenBower not answering. */

import { BowerColumnTypeSchema, type BowerColumnType, type OpenBowerSignalColumn } from "@magpie/schema";

/** What a signal with no columns shows where its columns would be. */
export const NO_COLUMNS = "No columns";

/** Under a saved signal's columns in Settings until Refresh columns says
 * what it found. */
export const COLUMNS_HINT = "Changed in OpenBower? Refresh to read them again.";

/** Each column type this server knows (the schema's enum) as the page names
 * it: a type added there fails the typecheck until it's named here. */
export const COLUMN_TYPE: Record<BowerColumnType, string> = {
  text: "Text",
  number: "Number",
  url: "URL",
  datetime: "Date and time",
  date: "Date",
};

/** A column's type as the page says it; one OpenBower added that this
 * server doesn't know reads as OpenBower says it. */
export function columnTypeLabel(type: string): string {
  const known = BowerColumnTypeSchema.safeParse(type);
  return known.success ? COLUMN_TYPE[known.data] : type;
}

/** What the footer says when OpenBower couldn't answer (the server's 502;
 * a URL that answers but not as a signal is refused under its box). */
export const OPENBOWER_DOWN = "OpenBower didn't answer. Try again in a minute.";

/** The footer's line for a failed save or refresh: OpenBower's fault said as
 * such, anything else as the request said it. */
export function footerOf(failure: { httpStatus?: number }, said: string): string {
  return failure.httpStatus === 502 ? OPENBOWER_DOWN : said;
}

/** What a Refresh columns found, in a few words: the columns OpenBower
 * lists now against the ones saved (one added, removed, or renamed or
 * retyped under its key counts once). */
export function refreshOutcome(before: OpenBowerSignalColumn[], after: OpenBowerSignalColumn[]): string {
  const was = new Map(before.map((column) => [column.key, column]));
  const now = new Map(after.map((column) => [column.key, column]));
  let changed = 0;
  for (const [key, column] of now) {
    const old = was.get(key);
    if (!old || old.label !== column.label || old.type !== column.type) changed += 1;
  }
  for (const key of was.keys()) if (!now.has(key)) changed += 1;
  if (!changed) return "Columns are up to date.";
  return `${changed} ${changed === 1 ? "column" : "columns"} changed.`;
}
