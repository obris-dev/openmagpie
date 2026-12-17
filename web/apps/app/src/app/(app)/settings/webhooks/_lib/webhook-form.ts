import type { WebhookTest, WebhookWrite } from "@magpie/api-utils";
import { WebhookInputSchema, type WebhookWire } from "@magpie/schema";

import { newCheck, type CheckInto, type FormCheck } from "@/app/_lib/form-check";
import {
  AUTH_PATH,
  TARGET_FIELD,
  checkTarget,
  emptyTarget,
  targetConfig,
  targetOf,
  type WebhookTarget,
} from "@/app/_lib/webhook-target";

/** A saved webhook's form: its name, and its target as a step's own is held
 * (`src/app/_lib/webhook-target.ts`), so both check and send the same way. */
export type WebhookFormValues = { name: string } & WebhookTarget;

/** Where the name's messages sit (the server's key for it too). */
export const NAME_FIELD = "name";

/** How long a name can be: the contract's limit. */
export const NAME_MAX = WebhookInputSchema.shape.name.maxLength ?? undefined;

/** A new webhook: nothing typed, POST, no auth. */
export function emptyWebhookForm(): WebhookFormValues {
  return { name: "", ...emptyTarget() };
}

/** A saved webhook's values, its secrets masked as they came. */
export function webhookFormOf(webhook: WebhookWire): WebhookFormValues {
  return { name: webhook.name, ...targetOf(webhook) };
}

/** What saving sends: the name and the target (a secret left masked keeps
 * the saved one). */
export function webhookWriteOf(values: WebhookFormValues): WebhookWrite {
  return { name: values.name.trim(), ...targetConfig(values) } satisfies WebhookWrite;
}

/** What Send a test sends: the target alone (no name), and the saved
 * webhook's id when there is one, so a secret left masked is its saved one. */
export function webhookTestOf(values: WebhookFormValues, webhookId: string | null): WebhookTest {
  return { ...targetConfig(values), webhook_id: webhookId } satisfies WebhookTest;
}

/** The name (required) and the target's checks. */
export function checkWebhookForm(values: WebhookFormValues): FormCheck {
  const check = checkWebhookTarget(values);
  if (!values.name.trim()) check.required.unshift(NAME_FIELD);
  return check;
}

/** The target's checks alone: what Send a test needs (it sends no name). */
export function checkWebhookTarget(values: WebhookFormValues): CheckInto {
  const check = newCheck();
  checkTarget(values, check);
  return check;
}

/** Each value's field, where its messages sit. */
const FIELD_OF: Record<Exclude<keyof WebhookFormValues, "savedHost">, string> = {
  name: NAME_FIELD,
  url: TARGET_FIELD.URL,
  method: TARGET_FIELD.METHOD,
  headers: TARGET_FIELD.HEADERS,
  auth: TARGET_FIELD.AUTH,
};

/** The fields whose values differ between `before` and `after`, so the
 * server's messages about them (and only them) clear. */
export function editedFields(before: WebhookFormValues, after: WebhookFormValues): string[] {
  const keys = Object.keys(FIELD_OF) as (keyof typeof FIELD_OF)[];
  return keys.filter((key) => before[key] !== after[key]).map((key) => FIELD_OF[key]);
}

/** Whether a refusal's key is one a field shows (the name, the target's
 * fields, an auth box, the headers or one of them); any other is said in
 * the footer. */
export function isFieldKey(key: string): boolean {
  const shown: string[] = [NAME_FIELD, ...Object.values(TARGET_FIELD), ...Object.values(AUTH_PATH)];
  return shown.includes(key) || key.startsWith(`${TARGET_FIELD.HEADERS}.`);
}

/** A refusal split for the form: the messages a field shows, under it, and
 * the footer's line (the first message no field shows; the response's own
 * message when it named no field; none when each one has a field). */
export function splitRefusal(fields: Record<string, string>, message: string): { fields: Record<string, string>; footer: string } {
  const entries = Object.entries(fields);
  return {
    fields: Object.fromEntries(entries.filter(([key]) => isFieldKey(key))),
    footer: entries.find(([key]) => !isFieldKey(key))?.[1] ?? (entries.length ? "" : message),
  };
}
