/** Names typed in a step's list that become keys (an Extract field's result
 * key, a Log row's name in its line): one style for every new key, a saved
 * key kept while its name is left as it was, and one rule for two rows
 * saved as the same key. Shared by the forms whose rows are named. */

import type { CheckInto } from "./view";

let rowCount = 0;
/** A key for a new row in any list inside a step (for React; never sent),
 * one count for every list so no two rows on a page share one. */
export function nextRowKey(prefix: string): string {
  rowCount += 1;
  return `${prefix}-${rowCount}`;
}

/** How long a key is: the contract's limit on a field name and an input
 * map's key (a test holds it to both). */
export const FIELD_NAME_MAX = 64;

/** The key a typed name is saved as, made the way GitHub names a repository:
 * lower case, spaces to `_`, accents dropped to their letter, anything else
 * left out, so every new key has one style ("Company" and "Company name" are
 * `company` and `company_name`; "Start - end" is `start_end`). "" when
 * nothing usable is left. A saved key is kept as it is (`rowKey`). */
export function fieldKey(typed: string): string {
  return typed
    .trim()
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/\s+/g, "_")
    .replace(/[^a-z0-9_-]/g, "")
    // A run of separators is one: `_` if it holds one, else `-`.
    .replace(/[_-]{2,}/g, (run) => (run.includes("_") ? "_" : "-"))
    .replace(/^[_-]+|[_-]+$/g, "")
    .slice(0, FIELD_NAME_MAX)
    // A cut can leave one at the end.
    .replace(/[_-]+$/, "");
}

/** A row with a name: as typed, and the key it was saved as (null for a new
 * row). */
export type NamedRow = { name: string; saved: string | null };

/** The key a row is saved as: its saved key while its name is left as it was
 * (a step saved with `Company`, by the CLI or before keys had one style,
 * isn't renamed under what reads it), otherwise its name made a key. */
export function rowKey(row: NamedRow): string {
  const typed = row.name.trim();
  return row.saved !== null && typed === row.saved ? row.saved : fieldKey(typed);
}

/** Each row's name checked, under `namePath(index)`: an empty one is
 * required, one that makes no key or a key another row has is a problem. Of
 * rows saved as one key, the one that keeps it is a saved row left as it was
 * (nobody touched it, so it isn't the one to blame), else the first. */
export function checkNames(
  rows: readonly NamedRow[],
  namePath: (index: number) => string,
  { required, problems }: CheckInto,
): void {
  const keys = rows.map((row) => (row.name.trim() ? rowKey(row) : null));
  const keeper = (key: string) => {
    const unchanged = keys.findIndex((other, index) => other === key && rows[index]!.saved === key);
    return unchanged >= 0 ? unchanged : keys.indexOf(key);
  };
  rows.forEach((_, index) => {
    const key = keys[index];
    if (key === null) required.push(namePath(index));
    else if (!key) problems[namePath(index)] = "Use letters a to z or numbers.";
    else if (keeper(key) !== index) problems[namePath(index)] = `Another field is saved as ${key}.`;
  });
}
