/** An OpenBower signal's columns as the app shows them, wherever it does
 * (Settings | OpenBower, an OpenBower step): their type names, what an empty
 * list says, the hint, what a Refresh found, and OpenBower not answering;
 * the checks on new columns' names (`checkColumnLabels`), and when a failed
 * create may have made the signal anyway (`mayHaveMade`). Shared by
 * Settings' New signal and an OpenBower step's. */

import { FAILURE } from "@magpie/api-utils";
import { BowerColumnTypeSchema, type BowerColumnType, type OpenBowerSignalColumn } from "@magpie/schema";

import type { CheckInto } from "./form-check";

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

/** Whether a failed request that makes a signal in OpenBower (Settings'
 * New signal, a step's) may have made it anyway: a failure after the
 * request went out (a 5xx: OpenBower's 502 or this server's own; or no answer
 * in time). Retrying then could make a second one, so each surface sends the
 * person to look first, in its own words. */
export function mayHaveMade(failure: { httpStatus?: number; reason?: string }): boolean {
  return (failure.httpStatus ?? 0) >= 500 || failure.reason === FAILURE.UNREACHABLE;
}

/** A new signal's column names, checked as the server checks them before
 * anything is made (a subset of its rules, never refusing what it takes): a
 * blank one is required, one named as an earlier one (ignoring case and
 * spaces at the ends) is refused on the later row as it's typed. `pathOf`
 * names row `index`'s name box. */
export function checkColumnLabels(labels: readonly string[], pathOf: (index: number) => string, check: CheckInto): void {
  const seen = new Map<string, string>();
  labels.forEach((typed, index) => {
    const label = typed.trim();
    if (!label) {
      check.required.push(pathOf(index));
      return;
    }
    const folded = label.toLowerCase();
    const earlier = seen.get(folded);
    if (earlier) check.problems[pathOf(index)] = `Another column is named ${earlier}.`;
    else seen.set(folded, label);
  });
}
