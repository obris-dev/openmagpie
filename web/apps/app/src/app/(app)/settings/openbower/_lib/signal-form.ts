import { fieldErrors, type OpenBowerSignalEditWrite, type OpenBowerSignalImportWrite } from "@magpie/api-utils";
import { OpenBowerSignalImportSchema, type OpenBowerSignalWire } from "@magpie/schema";

import { newCheck, splitRefusalBy, type FormCheck } from "@/app/_lib/form-check";
import { footerOf } from "@/app/_lib/signal-columns";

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

/** A failed save or refresh, split for the drawer: each setting's message
 * under its box (a refresh's saved URL that stopped working goes under the
 * URL, beside Replace), anything else in the footer. */
export function signalRefusalOf(failure: { body?: unknown; message: string; httpStatus?: number }): {
  fields: Record<string, string>;
  footer: string;
} {
  return splitSignalRefusal(fieldErrors(failure.body), footerOf(failure, failure.message));
}

