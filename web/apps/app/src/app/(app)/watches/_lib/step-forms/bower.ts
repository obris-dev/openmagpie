import {
  BowerColumnTypeSchema,
  InputRefSchema,
  type BowerConfig,
  type BowerConnectStepNotSavedResponse,
  type InputRef,
  type OpenBowerSignalColumn,
  type StepInputsResponse,
} from "@magpie/schema";

import { newCheck } from "@/app/_lib/form-check";
import { nextRowKey } from "@/app/_lib/row-key";
import {
  COLUMNS_FULL,
  DELIVERY_FIELD,
  DELIVERY_MAP,
  DELIVERY_MAX_FIELDS,
  ROW_SHAPE,
  cadenceConfig,
  cadenceOf,
  startCadence,
  checkCadence,
  sourceField,
  unreadableDelivery,
  type Cadence,
  type RowsSpec,
} from "./delivery";
import {
  NEEDS_A_COLUMN,
  STEP_SIGNAL_FIELD,
  TEST_ONCE_MADE,
  SIGNAL_MADE_ID,
  checkNewSignal,
  withConnectionProblem,
  startingSignal,
  type NewSignal,
} from "./new-signal";
import type { StepConfig, StepForm } from "./view";

/** An OpenBower step's settings as the form sends them, keyed as the contract
 * names them: the saved signal it sends to, the signal's columns it fills
 * (`columns`, column key to input) and when. */
export const BOWER_FIELD = {
  SIGNAL_ID: "signal_id",
  COLUMNS: DELIVERY_MAP.COLUMNS,
  DELIVERY: DELIVERY_FIELD.DELIVERY,
  EVERY: DELIVERY_FIELD.EVERY,
} as const;

/** What the list of columns is headed. */
export const BOWER_LIST_HEADING = "Columns";

/** Its columns: a map keyed by the signal's columns (its own list edits
 * them, `ColumnsField`). */
export const BOWER_ROWS: RowsSpec = { field: BOWER_FIELD.COLUMNS, heading: BOWER_LIST_HEADING, shape: ROW_SHAPE.MAP };

export { NEEDS_A_COLUMN } from "./new-signal";

/** One row: the signal's column it fills (`column`, its key in the
 * signal, never typed) and what fills it (`source`, null until picked).
 * `key` is the row's own (for React), never sent. */
export type ColumnFill = { key: string; column: string; source: InputRef | null };

/** An OpenBower step's form: the saved signal (null until one is picked, and
 * for a step that sends to its own URL) and its rows, or a new signal made
 * from the step when it's saved (`newSignal`; the two never both), and when. */
export type BowerValues = Cadence & { signalId: string | null; rows: ColumnFill[]; newSignal: NewSignal | null };

/** Where row `index`'s From sits: `columns[2].source`. */
export function columnSourcePath(index: number): string {
  return `${BOWER_FIELD.COLUMNS}[${index}].source`;
}

export function columnFill(column: string, source: InputRef | null = null): ColumnFill {
  return { key: nextRowKey("column"), column, source };
}

function savedRows(config: StepConfig): ColumnFill[] {
  const saved = config[BOWER_FIELD.COLUMNS];
  if (typeof saved !== "object" || saved === null || Array.isArray(saved)) return [];
  return Object.entries(saved).flatMap(([column, source]) => {
    const read = InputRefSchema.safeParse(source);
    return read.success ? [columnFill(column, read.data)] : [];
  });
}

/** The signal's columns no row fills yet, in the signal's order. */
export function unfilledColumns(columns: readonly OpenBowerSignalColumn[], rows: readonly ColumnFill[]): OpenBowerSignalColumn[] {
  const filled = new Set(rows.map((row) => row.column));
  return columns.filter((column) => !filled.has(column.key));
}

/** The rows whose column the signal no longer has (deleted in OpenBower).
 * Kept, and saved as they are: OpenBower skips a key its signal doesn't hold
 * and lands the rest of the row (openbower#194). */
export function goneColumns(columns: readonly OpenBowerSignalColumn[], rows: readonly ColumnFill[]): Set<string> {
  const held = new Set(columns.map((column) => column.key));
  return new Set(rows.filter((row) => !held.has(row.column)).map((row) => row.column));
}

/** Another signal picked: its columns' rows kept (a column it shares by key),
 * the rest dropped (they'd name columns it doesn't have). */
export function rowsForSignal(rows: readonly ColumnFill[], columns: readonly OpenBowerSignalColumn[]): ColumnFill[] {
  const held = new Set(columns.map((column) => column.key));
  return rows.filter((row) => held.has(row.column));
}

/** The step's values once `signal` is picked, from the menu or after Import:
 * its id, and the rows for columns it has. */
export function withSignal(values: BowerValues, signal: { id: string; columns?: OpenBowerSignalColumn[] }): BowerValues {
  return { ...values, signalId: signal.id, rows: rowsForSignal(values.rows, signal.columns ?? []), newSignal: null };
}

/** New signal picked in Send to: no saved signal, its columns to be read. */
export function withNewSignal(values: BowerValues): BowerValues {
  return { ...values, signalId: null, rows: [], newSignal: startingSignal() };
}

/** The signal was made and saved but the step wasn't (a 409
 * `step_not_saved`): the step now sends to that saved signal, each of its
 * columns filled as the new signal's were, so saving again saves the step
 * and makes nothing. */
export function withSavedSignal(values: BowerValues, refusal: BowerConnectStepNotSavedResponse): BowerValues {
  const rows = Object.entries(refusal.column_map ?? {}).map(([column, source]) => columnFill(column, source));
  return { ...values, signalId: refusal.signal_id, rows, newSignal: null };
}

/** The account's OpenBower connection can't make the new signal (said by
 * the connect when the step was saved): which problem, the name and columns
 * kept. */
export function withNotConnected(values: BowerValues, failure: { code?: string; message: string }): BowerValues {
  if (!values.newSignal) throw new Error("withNotConnected: the step has no new signal");
  const newSignal = withConnectionProblem(values.newSignal, failure);
  if (!newSignal) throw new Error(`withNotConnected: ${failure.code ?? "no code"} isn't a connection problem`);
  return { ...values, newSignal };
}

/** A name as compared for a match: lower case, letters and digits only
 * ("Job title", "job_title" and "jobTitle" are one). */
function comparable(name: string): string {
  return name.toLowerCase().replace(/[^a-z0-9]/g, "");
}

/** What fills a column added to the list, before anything is picked: the
 * item's field, else the output of a step before this one (ranked below
 * `before`, this step's place; a later step hasn't run for the item yet),
 * whose name matches the column's label or key. Only for a Text column,
 * which takes any value: a column of another type is picked by the person,
 * since a guess there could be refused by OpenBower (whole push). Null when
 * nothing is preset (its From is picked on the row). */
export function presetSource(
  column: OpenBowerSignalColumn,
  inputs: StepInputsResponse | null,
  before: number,
): InputRef | null {
  if (!inputs || column.type !== BowerColumnTypeSchema.enum.text) return null;
  const names = new Set([comparable(column.label), comparable(column.key)]);
  const field = (inputs.item ?? []).find((option) => names.has(comparable(option.field)));
  if (field) return field.field;
  for (const step of inputs.steps ?? []) {
    // An API from before the order rule still lists the steps after this one.
    if (step.rank >= before) continue;
    const output = (step.fields ?? []).find((name) => names.has(comparable(name)));
    if (output) return { step: step.step, field: output };
  }
  return null;
}

/** The rows for `columns` added to the list, each preset where it can be
 * (`presetSource`; `before`, this step's place). */
export function addedRows(
  columns: readonly OpenBowerSignalColumn[],
  inputs: StepInputsResponse | null,
  before: number,
): ColumnFill[] {
  return columns.map((column) => columnFill(column.key, presetSource(column, inputs, before)));
}

/** A row's source in words for the picker: the field, or "Choose a field". */
export function sourceText(source: InputRef | null): string {
  return source === null ? "Choose a field" : sourceField(source);
}

export const BOWER_FORM: StepForm<BowerValues, BowerConfig> = {
  fields: Object.values(BOWER_FIELD),
  maps: [BOWER_FIELD.COLUMNS],
  fieldOf: {
    signalId: BOWER_FIELD.SIGNAL_ID,
    rows: BOWER_FIELD.COLUMNS,
    newSignal: STEP_SIGNAL_FIELD.LINE,
    delivery: BOWER_FIELD.DELIVERY,
    every: BOWER_FIELD.EVERY,
  },
  // As each post comes: a row a post fills lands in the sheet when it's matched.
  empty: () => ({ signalId: null, rows: [], newSignal: null, ...startCadence() }),
  fromConfig: (config) => ({
    // A step that sends to its own URL opens with no signal: picking one moves it.
    signalId: typeof config[BOWER_FIELD.SIGNAL_ID] === "string" ? (config[BOWER_FIELD.SIGNAL_ID] as string) : null,
    rows: savedRows(config),
    newSignal: null,
    ...cadenceOf(config),
  }),
  toConfig: (values, prior: StepConfig = {}) => ({
    ...prior,
    // Always sent: a save without it reads as a client too old to know it.
    [BOWER_FIELD.SIGNAL_ID]: values.signalId,
    url: null,
    [BOWER_FIELD.COLUMNS]: Object.fromEntries(
      values.rows.flatMap((row) => (row.source === null ? [] : [[row.column, row.source]])),
    ),
    ...cadenceConfig(values),
  }) as BowerConfig,
  unreadable: (config) => unreadableDelivery(config, BOWER_ROWS),
  changed: () => [],
  check: (values) => {
    const check = newCheck();
    if (values.newSignal) {
      checkNewSignal(values.newSignal, check);
      checkCadence(values, check);
      return check;
    }
    if (!values.signalId) check.required.push(BOWER_FIELD.SIGNAL_ID);
    if (values.rows.length === 0) {
      check.required.push(BOWER_FIELD.COLUMNS);
      check.said = { [BOWER_FIELD.COLUMNS]: NEEDS_A_COLUMN };
    }
    if (values.rows.length > DELIVERY_MAX_FIELDS) {
      check.problems[BOWER_FIELD.COLUMNS] = `${COLUMNS_FULL}.`;
    }
    values.rows.forEach((row, index) => {
      if (row.source === null) check.required.push(columnSourcePath(index));
    });
    checkCadence(values, check);
    return check;
  },
  // The line under Send to says why: there's nothing to send to yet.
  testOff: (values) => (values.newSignal ? { reason: TEST_ONCE_MADE, describedBy: SIGNAL_MADE_ID } : null),
};
