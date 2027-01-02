/** Names typed in a step's list: those that become keys (an Extract field's
 * result key, a Log row's name in its line), with one style for every new
 * key, a saved key kept while its name is left as it was, and one rule for
 * two rows saved as the same key; and labels saved as typed (a Slack card's
 * lines), one rule for two that read the same. Shared by the forms whose
 * rows are named. */

import type { CheckInto } from "@/app/_lib/form-check";


/** How long a name is: the contract's limit on a field name, an input map's
 * key and a Slack line's label (a test holds it to each). */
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

/** The label a row is saved as, for rows saved as typed rather than as a
 * key: its saved label while left as it was (one saved with spaces around
 * it by the CLI keeps them), otherwise as typed, trimmed. */
export function rowLabel(row: NamedRow): string {
  return row.saved !== null && row.name === row.saved ? row.saved : row.name.trim();
}

/** Each row's label checked, under `labelPath(index)`, for rows saved as
 * typed (a Slack card's lines, each `one`): an empty one is required, and no
 * two can be saved as the same. */
export function checkLabels(
  rows: readonly NamedRow[],
  labelPath: (index: number) => string,
  one: string,
  { required, problems }: CheckInto,
): void {
  const labels = rows.map(rowLabel);
  labels.forEach((label, index) => {
    if (!rows[index]!.name.trim()) required.push(labelPath(index));
    else if (labels.indexOf(label) !== index) problems[labelPath(index)] = `Another ${one} has this label.`;
  });
}
