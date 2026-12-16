import { type WebhookConfig } from "@magpie/schema";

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
  startDelivery,
  unreadableDelivery,
  type DeliveryValues,
} from "./delivery";
import type { StepConfig, StepForm } from "./view";

/** A webhook step's settings as the form sends them, keyed as the contract
 * names them: what it sends and when (`DELIVERY_FIELD`), and where and how
 * it signs in (`TARGET_FIELD`, a webhook target's, `src/app/_lib/webhook-target.ts`). */
export const WEBHOOK_FIELD = { ...DELIVERY_FIELD, ...TARGET_FIELD } as const;

/** A webhook step's form: what it sends and when, and where. */
export type WebhookValues = DeliveryValues & WebhookTarget;

/** What the list of what it sends is headed. */
export const WEBHOOK_LIST_HEADING = "What it sends";

/** What of a saved webhook step the form can't show: the delivery's
 * (`unreadableDelivery`) and the target's (`unreadableTarget`). */
export function unreadableWebhook(config: StepConfig): string[] {
  return [...unreadableDelivery(config, WEBHOOK_FIELD.FIELDS, WEBHOOK_LIST_HEADING), ...unreadableTarget(config)];
}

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
  },
  empty: () => ({ ...startDelivery(), ...emptyTarget() }),
  fromConfig: (config) => ({ ...deliveryOf(config, WEBHOOK_FIELD.FIELDS), ...targetOf(config) }),
  toConfig: (values, prior: StepConfig = {}) => ({
    ...prior,
    ...deliveryConfig(values, WEBHOOK_FIELD.FIELDS),
    ...targetConfig(values),
  }),
  unreadable: unreadableWebhook,
  changed: targetChanged,
  check: (values) => {
    const check = newCheck();
    checkTarget(values, check);
    checkDelivery(values, WEBHOOK_FIELD.FIELDS, check);
    return check;
  },
};
