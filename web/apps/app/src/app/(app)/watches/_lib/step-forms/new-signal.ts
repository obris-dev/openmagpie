import { FAILURE, RESULT, fieldErrors, isGone, type ApiResult, type BowerConnectNewWrite } from "@magpie/api-utils";
import {
  BowerColumnTypeSchema,
  BowerConnectNewSchema,
  BowerConnectStepNotSavedResponseSchema,
  ConnectionProblemSchema,
  DeliveryCadenceSchema,
  NewSignalColumnSchema,
  type BowerConnectResponse,
  type BowerConnectStepNotSavedResponse,
  type ConnectionProblem,
  type InputRef,
  type StepInputsResponse,
} from "@magpie/schema";

import type { CheckInto } from "@/app/_lib/form-check";
import { nextRowKey } from "@/app/_lib/row-key";
import { checkColumnLabels, mayHaveMade } from "@/app/_lib/signal-columns";
import { COLUMNS_FULL, DELIVERY_FIELD, DELIVERY_MAX_FIELDS, cadenceConfig, sameSource, type Cadence } from "./delivery";
import { newStepRank, type StepPlace } from "./place";
import type { StepSave } from "./save-words";

/** Where a new signal's starting columns stand: still being read, read, or
 * not to be had (OpenBower not connected, or the read failed: `said`). */
export const NEW_SIGNAL_START = {
  LOADING: "loading",
  READY: "ready",
  NOT_CONNECTED: "not_connected",
  FAILED: "failed",
} as const;
export type NewSignalStart = (typeof NEW_SIGNAL_START)[keyof typeof NEW_SIGNAL_START];

/** A new signal's fields, by the ids its form gives them: the line that
 * stands for it until its columns are read (`LINE`: not connected, a failed
 * read), its name, and its columns (a column's name is `signal.columns[2]`'s
 * `label`). Kept apart from a saved signal's `columns`, which name keys. */
export const STEP_SIGNAL_FIELD = { LINE: "signal", NAME: "signal.name", COLUMNS: "signal.columns" } as const;

/** The most a new signal's name, and a column's, holds (the connect's own
 * bounds). */
export const NEW_SIGNAL_NAME_MAX = BowerConnectNewSchema.shape.name.unwrap().maxLength ?? undefined;
export const NEW_COLUMN_NAME_MAX = NewSignalColumnSchema.shape.label.maxLength ?? undefined;

/** Under Columns when Save is pressed with none (DESIGN.md, "A record needs
 * its parts"). */
export const NEEDS_A_COLUMN = "Add at least one column.";

/** One column of a new signal: its name (editable), what fills it (fixed: to
 * fill it from something else, remove it and add that), and its type as the
 * server will derive it from the source (shown, never sent). `key` is the
 * row's own, for React. */
export type NewColumn = { key: string; label: string; source: InputRef; type: string };

/** A new signal, made with the step when it's saved. `problem` is why the
 * account's OpenBower connection can't make it (NOT_CONNECTED), `said` the
 * words to show for that or for a failed read. */
export type NewSignal = {
  start: NewSignalStart;
  name: string;
  columns: NewColumn[];
  problem?: ConnectionProblem;
  said?: string;
};

/** A new signal's settings as the connect takes them, without the step's
 * place (the drawer adds `step_id` or `rank`). */
export type NewSignalWrite = Omit<BowerConnectNewWrite, "step_id" | "rank">;

/** Where row `index`'s name sits: `signal.columns[2].label`. */
export function newColumnPath(index: number): string {
  return `${STEP_SIGNAL_FIELD.COLUMNS}[${index}].label`;
}

/** New signal picked: its columns not read yet. */
export function startingSignal(): NewSignal {
  return { start: NEW_SIGNAL_START.LOADING, name: "", columns: [] };
}

/** A new signal once its starting columns read again (Check again, after
 * OpenBower wasn't connected): as it was typed when it had been read before,
 * else as the server starts it. */
export function readyAgain(signal: NewSignal, answer: BowerConnectResponse): NewSignal {
  if (!signal.columns.length) return startedFrom(answer);
  return { ...signal, start: NEW_SIGNAL_START.READY, problem: undefined, said: undefined };
}

/** The new signal as the server would start it (a dry run of the connect
 * with no columns named): the name it would be saved as, and its starting
 * columns, each with its name, type and what fills it. */
export function startedFrom(answer: BowerConnectResponse): NewSignal {
  const columns = (answer.columns ?? []).flatMap((column) =>
    column.source == null
      ? []
      : [{ key: nextRowKey("new-column"), label: column.label, source: column.source, type: column.type }],
  );
  return { start: NEW_SIGNAL_START.READY, name: answer.signal_name, columns };
}

/** What a field's column would be called and typed, as the step's fields
 * list gives it (an item field's label and type; another step's output by
 * its label, text when the list says nothing). */
export function newColumnFor(source: InputRef, inputs: StepInputsResponse | null): NewColumn {
  const key = nextRowKey("new-column");
  if (typeof source === "string") {
    const option = inputs?.item?.find((one) => one.field === source);
    return { key, label: option?.label ?? source, source, type: option?.column_type ?? BowerColumnTypeSchema.enum.text };
  }
  const step = inputs?.steps?.find((one) => one.step === source.step);
  const output = step?.outputs?.find((one) => one.field === source.field);
  return { key, label: output?.label ?? source.field, source, type: output?.column_type ?? BowerColumnTypeSchema.enum.text };
}

/** Columns added from Add a column (one, or Add all), after the rest; one
 * already in the signal is left out. */
export function withColumns(signal: NewSignal, sources: readonly InputRef[], inputs: StepInputsResponse | null): NewSignal {
  const fresh = sources.filter((source) => !signal.columns.some((column) => sameSource(column.source, source)));
  return { ...signal, columns: [...signal.columns, ...fresh.map((source) => newColumnFor(source, inputs))] };
}

/** What a new signal needs before the step can save (checked as the server
 * would, a subset of its rules): its columns read (until then the line that
 * stands for them takes the focus), a name, at least one column, each named,
 * no two alike. */
export function checkNewSignal(signal: NewSignal, check: CheckInto): void {
  if (signal.start !== NEW_SIGNAL_START.READY) {
    check.required.push(STEP_SIGNAL_FIELD.LINE);
    return;
  }
  if (!signal.name.trim()) check.required.push(STEP_SIGNAL_FIELD.NAME);
  if (signal.columns.length === 0) {
    check.required.push(STEP_SIGNAL_FIELD.COLUMNS);
    check.said = { ...check.said, [STEP_SIGNAL_FIELD.COLUMNS]: NEEDS_A_COLUMN };
  }
  if (signal.columns.length > DELIVERY_MAX_FIELDS) {
    check.problems[STEP_SIGNAL_FIELD.COLUMNS] = `${COLUMNS_FULL}.`;
  }
  checkColumnLabels(
    signal.columns.map((column) => column.label),
    newColumnPath,
    check,
  );
}

/** The connect's body for `signal` and the step's timing (a form sends what
 * it shows, so an edited step's timing is sent as it stands). */
export function newSignalWrite(signal: NewSignal, cadence: Cadence): NewSignalWrite {
  return {
    new_signal: true,
    name: signal.name.trim(),
    columns: signal.columns.map((column) => ({ label: column.label.trim(), source: column.source })),
    ...cadenceConfig(cadence),
  };
}

/** The starting columns' read, as the connect's dry run takes it: no name
 * (the server's default) and no columns (its starting set). Its timing is
 * any the server takes (the contract asks for one): the save sends the
 * step's own, and a timing the server would refuse is said under Delivery
 * then, never here where Delivery isn't shown. */
export function startingWrite(): NewSignalWrite {
  return { new_signal: true, delivery: DeliveryCadenceSchema.enum.instant };
}

/** A refused connect's messages: those about the body's own fields under
 * the form's fields (the name, the columns, a column by its row, the
 * timing), and the first one no field shows (the step it's for, a full
 * chain), for above the buttons. */
export function newSignalRefusal(errors: Record<string, string>): { fields: Record<string, string>; other: string | null } {
  const fields: Record<string, string> = {};
  let other: string | null = null;
  for (const [key, message] of Object.entries(errors)) {
    const row = /^columns\[(\d+)\]\.(label|source)$/.exec(key);
    const field = row
      ? newColumnPath(Number(row[1]))
      : key === "name"
        ? STEP_SIGNAL_FIELD.NAME
        : key === "columns"
          ? STEP_SIGNAL_FIELD.COLUMNS
          : key === DELIVERY_FIELD.DELIVERY || key === DELIVERY_FIELD.EVERY
            ? key
            : null;
    if (field) fields[field] ??= message;
    else other ??= message;
  }
  return { fields, other };
}

/** The line above the buttons once the signal was made and saved but the
 * step wasn't (a 409 `step_not_saved`): the drawer's own words, from the
 * answer's fields (the server's `detail` says the next step for every client;
 * here it's done, Send to already holds the signal). `save` is the drawer's
 * own button, as it reads. */
export function notSavedWords(refusal: BowerConnectStepNotSavedResponse, save: StepSave): string {
  return `${refusal.signal_name} was made in OpenBower and saved, but the step wasn't. ${save.label} to save it.`;
}

/** Under Send to while New signal is picked: when it's made, by the drawer's
 * own button. */
export function madeWhen(save: StepSave): string {
  return `Made in OpenBower when you ${save.verb} the step`;
}

/** The line under Send to while New signal is picked (its id after the
 * form's prefix): it says why Send a test is off. */
export const SIGNAL_MADE_ID = "signal-made";

/** Send a test's tooltip while New signal is picked: there's nothing to
 * send to yet. */
export const TEST_ONCE_MADE = "Send a test once the signal is made";

/** What stands for the columns while OpenBower isn't connected. */
export const NOT_CONNECTED = "OpenBower isn't connected";

/** `signal` once the connect said the account's OpenBower connection can't
 * make it (the coded 409, `code` a `ConnectionProblem`): which problem, and,
 * for a key OpenBower stopped taking, the server's words (it says what's
 * wrong; the line adds where to fix it). Null for any other failure. The
 * name and columns already read are kept, for when it's connected again. */
export function withConnectionProblem(signal: NewSignal, failure: { code?: string; message: string }): NewSignal | null {
  const problem = ConnectionProblemSchema.safeParse(failure.code);
  if (!problem.success) return null;
  const said = problem.data === ConnectionProblemSchema.enum.connection_reconnect ? failure.message : undefined;
  return { ...signal, start: NEW_SIGNAL_START.NOT_CONNECTED, problem: problem.data, said };
}

/** What a connect's answer means, for the step's save and for the starting
 * columns' read alike: the starting columns (a dry run's `answer`), saved
 * (`signalId`), saved with an answer that didn't read (off the contract, or
 * a real save naming no signal: everything was saved all the same), maybe
 * made (a failure after the request went out: retrying could make a second
 * signal), the signal saved and the step not (`refusal`), the connection
 * can't make it (`failure`), the step or its watch deleted elsewhere (`gone`:
 * the watch 404s, or the step it's for isn't on it, refused under `step_id`),
 * or refused as asked (nothing made: its messages under the body's fields,
 * the rest whole). */
export const CONNECT_OUTCOME = {
  STARTING: "starting",
  SAVED: "saved",
  SAVED_UNREAD: "saved_unread",
  MAYBE_MADE: "maybe_made",
  NOT_SAVED: "not_saved",
  NOT_CONNECTED: "not_connected",
  GONE: "gone",
  REFUSED: "refused",
} as const;
export type ConnectOutcome =
  | { kind: typeof CONNECT_OUTCOME.STARTING; answer: BowerConnectResponse }
  | { kind: typeof CONNECT_OUTCOME.SAVED; signalId: string }
  | { kind: typeof CONNECT_OUTCOME.SAVED_UNREAD }
  | { kind: typeof CONNECT_OUTCOME.MAYBE_MADE }
  | { kind: typeof CONNECT_OUTCOME.NOT_SAVED; refusal: BowerConnectStepNotSavedResponse }
  | { kind: typeof CONNECT_OUTCOME.NOT_CONNECTED; failure: { code?: string; message: string } }
  | { kind: typeof CONNECT_OUTCOME.GONE }
  | { kind: typeof CONNECT_OUTCOME.REFUSED; fields: Record<string, string>; other: string | null };

/** A connect's answer, as `CONNECT_OUTCOME` sorts it (a sign-in lost is
 * the caller's, before this). */
export function connectOutcome(res: ApiResult<BowerConnectResponse>): ConnectOutcome {
  if (res.status === RESULT.OK) {
    if (res.data.dry_run) return { kind: CONNECT_OUTCOME.STARTING, answer: res.data };
    const signalId = res.data.signal_id;
    return signalId ? { kind: CONNECT_OUTCOME.SAVED, signalId } : { kind: CONNECT_OUTCOME.SAVED_UNREAD };
  }
  if (res.status !== RESULT.ERROR) throw new Error(`connectOutcome: ${res.status} is the caller's to handle`);
  if (res.reason === FAILURE.CONTRACT) return { kind: CONNECT_OUTCOME.SAVED_UNREAD };
  if (mayHaveMade(res)) return { kind: CONNECT_OUTCOME.MAYBE_MADE };
  const notSaved = BowerConnectStepNotSavedResponseSchema.safeParse(res.body);
  if (notSaved.success) return { kind: CONNECT_OUTCOME.NOT_SAVED, refusal: notSaved.data };
  if (ConnectionProblemSchema.safeParse(res.code).success) return { kind: CONNECT_OUTCOME.NOT_CONNECTED, failure: res };
  const fields = fieldErrors(res.body);
  if (isGone(res) || fields[STEP_ID] !== undefined) return { kind: CONNECT_OUTCOME.GONE };
  const found = newSignalRefusal(fields);
  return {
    kind: CONNECT_OUTCOME.REFUSED,
    fields: found.fields,
    other: found.other ?? (Object.keys(found.fields).length ? null : res.message),
  };
}

/** Where the connect puts the step: the saved one it's for (`step_id`), or
 * a new one at its place, none named when it goes last (so it stays last
 * whatever was added meanwhile). The starting columns' read and the save
 * send the same. */
export function connectPlace(place: StepPlace): { step_id: string } | { rank: number } | Record<string, never> {
  if (place.stepId !== undefined) return { step_id: place.stepId };
  const rank = newStepRank(place);
  return rank === null ? {} : { rank };
}

/** Above the buttons when a connect may have made the signal (and the
 * step): retrying could make a second one, so it sends the person to look. */
export const CONNECT_MAYBE_MADE =
  "OpenBower may have made the signal, and the step may have been saved. Check this watch's steps and Settings | OpenBower before trying again.";

/** The connect's field for the saved step it's for. */
const STEP_ID = "step_id";

/** What stands for the columns when their read failed. */
export const NOT_READ = "Couldn't load the starting columns.";

/** What the line says, beside Retry, when the starting columns' read didn't
 * answer them (`outcome`, a failure other than not connected or gone): what
 * the server refused in its own words, else that they couldn't be loaded
 * (it didn't answer, or answered off the contract). */
export function notReadWords(outcome: ConnectOutcome): string {
  return outcome.kind === CONNECT_OUTCOME.REFUSED ? (outcome.other ?? NOT_READ) : NOT_READ;
}
