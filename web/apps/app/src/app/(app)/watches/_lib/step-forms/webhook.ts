import { WebhookMethodSchema, type WebhookConfig } from "@magpie/schema";

import { newCheck } from "@/app/_lib/form-check";
import {
  AUTH_PATH,
  TARGET_FIELD,
  checkTarget,
  emptyTarget,
  targetChanged,
  targetConfig,
  targetOf,
  unreadableTarget,
  type WebhookTarget,
} from "@/app/_lib/webhook-target";
import {
  DELIVERY_FIELD,
  checkDelivery,
  deliveryConfig,
  deliveryOf,
  mapRows,
  startDelivery,
  unreadableDelivery,
  type DeliveryValues,
  type InputRowsSpec,
} from "./delivery";
import type { StepConfig, StepForm } from "./view";

/** A webhook step's settings as the form sends them, keyed as the contract
 * names them: what it sends and when (`DELIVERY_FIELD`), where and how it
 * signs in (`TARGET_FIELD`, a webhook target's, `src/app/_lib/webhook-target.ts`),
 * or the saved webhook it sends to instead (`WEBHOOK_ID`). */
export const WEBHOOK_FIELD = { ...DELIVERY_FIELD, ...TARGET_FIELD, WEBHOOK_ID: "webhook_id" } as const;

/** Where a step sends, in its Send to: its own URL (`OWN_URL`), or a saved
 * webhook's id. */
export const OWN_URL = "own";

/** A webhook step's form: what it sends and when, and where (`sendTo`: its
 * own target, the rest of these values, or a saved webhook). */
export type WebhookValues = DeliveryValues & WebhookTarget & { sendTo: string };

/** Whether the step sends to a saved webhook (its own target unused). */
export function sendsToSaved(values: Pick<WebhookValues, "sendTo">): boolean {
  return values.sendTo !== OWN_URL;
}

/** What the list of what it sends is headed. */
export const WEBHOOK_LIST_HEADING = "What it sends";

/** What it sends: a map of named inputs. */
export const WEBHOOK_ROWS: InputRowsSpec = mapRows(WEBHOOK_FIELD.FIELDS, WEBHOOK_LIST_HEADING);

/** What of a saved webhook step the form can't show: the delivery's
 * (`unreadableDelivery`) and the target's (`unreadableTarget`). */
export function unreadableWebhook(config: StepConfig): string[] {
  const target = typeof config[WEBHOOK_FIELD.WEBHOOK_ID] === "string" ? [] : unreadableTarget(config);
  return [...unreadableDelivery(config, WEBHOOK_ROWS), ...target];
}

/** The settings a step sending to a saved webhook has of its own: none (the
 * webhook brings them), so a switch from its own URL clears them. */
const NO_OWN_TARGET = {
  [WEBHOOK_FIELD.URL]: null,
  [WEBHOOK_FIELD.METHOD]: WebhookMethodSchema.enum.POST,
  [WEBHOOK_FIELD.HEADERS]: {},
  [WEBHOOK_FIELD.AUTH]: null,
};

export const WEBHOOK_FORM: StepForm<WebhookValues, WebhookConfig> = {
  // Each auth box before `auth`, so a refusal of one lands under its box.
  fields: [...Object.values(AUTH_PATH), ...Object.values(WEBHOOK_FIELD)],
  maps: [WEBHOOK_FIELD.FIELDS, WEBHOOK_FIELD.HEADERS],
  fieldOf: {
    rows: WEBHOOK_FIELD.FIELDS,
    delivery: WEBHOOK_FIELD.DELIVERY,
    every: WEBHOOK_FIELD.EVERY,
    url: WEBHOOK_FIELD.URL,
    auth: WEBHOOK_FIELD.AUTH,
    method: WEBHOOK_FIELD.METHOD,
    headers: WEBHOOK_FIELD.HEADERS,
    // Never edited: read from the saved URL.
    savedHost: WEBHOOK_FIELD.URL,
    sendTo: WEBHOOK_FIELD.WEBHOOK_ID,
  },
  empty: () => ({ ...startDelivery(), ...emptyTarget(), sendTo: OWN_URL }),
  fromConfig: (config) => {
    const saved = config[WEBHOOK_FIELD.WEBHOOK_ID];
    return {
      ...deliveryOf(config, WEBHOOK_ROWS),
      ...targetOf(config),
      sendTo: typeof saved === "string" && saved ? saved : OWN_URL,
    };
  },
  // Only the chosen place to send: the other's settings are cleared, so a
  // step never carries both (the server refuses that).
  toConfig: (values, prior: StepConfig = {}) => ({
    ...prior,
    ...deliveryConfig(values, WEBHOOK_ROWS),
    ...(sendsToSaved(values)
      ? { ...NO_OWN_TARGET, [WEBHOOK_FIELD.WEBHOOK_ID]: values.sendTo }
      : { ...targetConfig(values), [WEBHOOK_FIELD.WEBHOOK_ID]: null }),
  }),
  unreadable: unreadableWebhook,
  changed: (values) => (sendsToSaved(values) ? [] : targetChanged(values)),
  check: (values) => {
    const check = newCheck();
    if (!sendsToSaved(values)) checkTarget(values, check);
    checkDelivery(values, WEBHOOK_ROWS, check);
    return check;
  },
};
