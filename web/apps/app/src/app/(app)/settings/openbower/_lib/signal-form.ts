import { fieldErrors, type OpenBowerSignalEditWrite, type OpenBowerSignalImportWrite } from "@magpie/api-utils";
import {
  BowerColumnTypeSchema,
  OpenBowerSignalImportSchema,
  type BowerColumnType,
  type OpenBowerSignalColumn,
  type OpenBowerSignalWire,
} from "@magpie/schema";

import { newCheck, splitRefusalBy, type FormCheck } from "@/app/_lib/form-check";

/** A saved signal's settings, by the names the server files a refusal under. */
export const SIGNAL_FIELD = { NAME: "name", URL: "webhook_url" } as const;

/** The longest name the server keeps, from the contract. */
export const SIGNAL_NAME_MAX = OpenBowerSignalImportSchema.shape.name.maxLength ?? undefined;

export type SignalFormValues = { name: string; webhookUrl: string };

/** An import's empty form, or an edit's: its name, and its URL as a read
 * shows it (masked: SavedOr shows it as saved until it's replaced). */
export function signalFormOf(signal?: OpenBowerSignalWire): SignalFormValues {
  return { name: signal?.name ?? "", webhookUrl: signal?.webhook_url ?? "" };
}

/** What an import sends: the name and URL as typed. */
export function signalWriteOf(values: SignalFormValues): OpenBowerSignalImportWrite {
  return { name: values.name.trim(), webhook_url: values.webhookUrl.trim() };
}

/** What an edit sends: only what changed. The URL only when it was
 * replaced (the masked stand-in is never sent back); null when nothing
 * changed. */
export function signalEditOf(values: SignalFormValues, signal: OpenBowerSignalWire): OpenBowerSignalEditWrite | null {
  const name = values.name.trim();
  const url = values.webhookUrl.trim();
  const edit: OpenBowerSignalEditWrite = {
    ...(name !== signal.name ? { name } : {}),
    ...(url !== signal.webhook_url ? { webhook_url: url } : {}),
  };
  return Object.keys(edit).length ? edit : null;
}

/** What Add signal and Save need first: both boxes filled, in the order
 * the drawer shows them (the URL first), so the focus goes to the first
 * empty one. */
export function checkSignalForm(values: SignalFormValues): FormCheck {
  const check = newCheck();
  if (!values.webhookUrl.trim()) check.required.push(SIGNAL_FIELD.URL);
  if (!values.name.trim()) check.required.push(SIGNAL_FIELD.NAME);
  return check;
}

/** The settings an edit changed, so their messages clear (`withoutEdited`). */
export function editedSignalFields(before: SignalFormValues, after: SignalFormValues): string[] {
  return [
    ...(after.name !== before.name ? [SIGNAL_FIELD.NAME] : []),
    ...(after.webhookUrl !== before.webhookUrl ? [SIGNAL_FIELD.URL] : []),
  ];
}

const SHOWN: readonly string[] = Object.values(SIGNAL_FIELD);

/** A refusal split for the drawer: each setting's message under its box,
 * anything else (OpenBower not answering, changed meanwhile, a throttle) in
 * the footer. */
export function splitSignalRefusal(fields: Record<string, string>, message: string) {
  return splitRefusalBy(fields, message, (key) => SHOWN.includes(key));
}

/** What a signal with no columns shows where its columns would be. */
export const NO_COLUMNS = "No columns";

/** Under a signal's columns until Refresh columns says what it found (in
 * Settings and in an OpenBower step). */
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

/** A failed save or refresh, split for the drawer: each setting's message
 * under its box (a refresh's saved URL that stopped working goes under the
 * URL, beside Replace), anything else in the footer. */
export function signalRefusalOf(failure: { body?: unknown; message: string; httpStatus?: number }): {
  fields: Record<string, string>;
  footer: string;
} {
  return splitSignalRefusal(fieldErrors(failure.body), footerOf(failure, failure.message));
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
