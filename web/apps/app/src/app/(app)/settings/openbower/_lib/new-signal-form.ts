import { FAILURE, type OpenBowerSignalCreateWrite } from "@magpie/api-utils";
import { BowerColumnTypeSchema, ConnectionProblemSchema, type BowerColumnType } from "@magpie/schema";

import { newCheck, splitRefusalBy, type FormCheck } from "@/app/_lib/form-check";
import { COLUMN_TYPE } from "@/app/_lib/signal-columns";

/** A new signal's settings, by the names the server files a refusal under
 * (a column's label is `columns[<n>].label`). */
export const NEW_SIGNAL_FIELD = { NAME: "name", COLUMNS: "columns" } as const;

/** The most columns a signal keeps (the server's OPENBOWER_SIGNAL_COLUMNS_MAX). */
export const COLUMNS_MAX = 200;

/** A column row: `key` names the row while it's edited (never sent). */
export type ColumnRow = { key: string; label: string; type: BowerColumnType };
export type NewSignalValues = { name: string; columns: ColumnRow[] };

let rowCount = 0;

/** A new, empty column row: text, as most are. */
export function columnRow(): ColumnRow {
  rowCount += 1;
  return { key: `column-${rowCount}`, label: "", type: "text" };
}

/** The form a New signal starts from: no name, one empty column. */
export function newSignalFormOf(): NewSignalValues {
  return { name: "", columns: [columnRow()] };
}

/** A row's label as the server names it (`columns[2].label`): the only
 * part of a row the drawer has a box for. */
const COLUMN_LABEL_PATH = /^columns\[\d+\]\.label$/;

/** Where row `index`'s label is refused, as the server names it. */
export function columnLabelPath(index: number): string {
  return `${NEW_SIGNAL_FIELD.COLUMNS}[${index}].label`;
}

/** The column types to pick from, in the contract's order, as the page
 * names them. */
export const COLUMN_TYPE_OPTIONS = BowerColumnTypeSchema.options.map((type) => ({
  value: type,
  label: COLUMN_TYPE[type],
}));

/** What Create signal needs first, in the drawer's order (the name, then
 * each column's label), so the focus goes to the first empty box; and a
 * column named as an earlier one (ignoring case and spaces at the ends, as
 * the server compares them), said on the later row before anything is sent. */
export function checkNewSignalForm(values: NewSignalValues): FormCheck {
  const check = newCheck();
  if (!values.name.trim()) check.required.push(NEW_SIGNAL_FIELD.NAME);
  const seen = new Map<string, string>();
  values.columns.forEach((row, index) => {
    const label = row.label.trim();
    if (!label) {
      check.required.push(columnLabelPath(index));
      return;
    }
    const folded = label.toLowerCase();
    const earlier = seen.get(folded);
    if (earlier) check.problems[columnLabelPath(index)] = `Another column is named ${earlier}.`;
    else seen.set(folded, label);
  });
  return check;
}

/** What a create sends: the name and each column's label and type, in order. */
export function newSignalWriteOf(values: NewSignalValues): OpenBowerSignalCreateWrite {
  return {
    name: values.name.trim(),
    columns: values.columns.map((row) => ({ label: row.label.trim(), type: row.type })),
  };
}

/** A refusal split for the drawer: the name's and each column's message
 * under its box, the list's own (none, two named alike) over the list,
 * anything else in the footer. */
export function splitNewSignalRefusal(fields: Record<string, string>, message: string) {
  return splitRefusalBy(
    fields,
    message,
    (key) => key === NEW_SIGNAL_FIELD.NAME || key === NEW_SIGNAL_FIELD.COLUMNS || COLUMN_LABEL_PATH.test(key),
  );
}

/** The footer's line when a create was refused for want of the account's
 * connection (the server's coded 409, `error` a `ConnectionProblem`), or
 * null for any other failure. The server says what's wrong (`detail`); the
 * page says where to fix it, as the CLI adds its command. Such a refusal
 * is never split into field errors: its keys are codes, not settings. */
export function connectionRefusalOf(failure: { code?: string; message: string }): string | null {
  const problem = ConnectionProblemSchema.safeParse(failure.code);
  if (!problem.success) return null;
  switch (problem.data) {
    case "connection_missing":
      return "OpenBower isn't connected anymore. Connect it on this page, then create the signal.";
    case "connection_reconnect":
      return `${failure.message} Open Manage on this page.`;
  }
}

/** What the footer says when a create may have made the signal in
 * OpenBower without saying so here (no answer, an answer this server
 * couldn't use, a failure after the request went out): retrying could make
 * a second one, so it sends the person to look first. */
export const MAYBE_MADE =
  "OpenBower may have made the signal. Check OpenBower before trying again, and import it if it's there.";

/** The footer's line for a failed create: any failure after the request
 * went out (a 5xx: OpenBower's 502 or this server's own error; or no
 * answer in time) said as possibly made; anything else as the request said
 * it. */
export function createFooterOf(failure: { httpStatus?: number; reason?: string }, said: string): string {
  const mayHaveGone = (failure.httpStatus ?? 0) >= 500 || failure.reason === FAILURE.UNREACHABLE;
  return mayHaveGone ? MAYBE_MADE : said;
}
