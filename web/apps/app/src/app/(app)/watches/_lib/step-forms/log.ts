import type { LogConfig } from "@magpie/schema";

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
import { newCheck } from "@/app/_lib/form-check";
import type { StepConfig, StepForm } from "./view";

/** A log step's settings as the form sends them, keyed as the contract names
 * them: what it logs and when (`DELIVERY_FIELD`), and its prefix. */
export const LOG_FIELD = { ...DELIVERY_FIELD, PREFIX: "prefix" } as const;

export const LOG_PREFIX = "[watch]";

/** What the list of what it logs is headed. */
export const LOG_LIST_HEADING = "What it logs";

/** What it logs: a map of named inputs. */
export const LOG_ROWS: InputRowsSpec = mapRows(LOG_FIELD.FIELDS, LOG_LIST_HEADING);

/** A log step's form: what it logs and when, and its prefix. */
export type LogValues = DeliveryValues & { prefix: string };

export const LOG_FORM: StepForm<LogValues, LogConfig> = {
  fields: Object.values(LOG_FIELD),
  maps: [LOG_FIELD.FIELDS],
  fieldOf: {
    rows: LOG_FIELD.FIELDS,
    delivery: LOG_FIELD.DELIVERY,
    every: LOG_FIELD.EVERY,
    prefix: LOG_FIELD.PREFIX,
  },
  empty: () => ({ ...startDelivery(), prefix: LOG_PREFIX }),
  fromConfig: (config) => ({
    ...deliveryOf(config, LOG_ROWS),
    prefix: typeof config.prefix === "string" ? config.prefix : LOG_PREFIX,
  }),
  toConfig: (values, prior: StepConfig = {}) => ({
    ...prior,
    ...deliveryConfig(values, LOG_ROWS),
    [LOG_FIELD.PREFIX]: values.prefix,
  }),
  unreadable: (config) => unreadableDelivery(config, LOG_ROWS),
  changed: (values) => (values.prefix === LOG_PREFIX ? [] : [values.prefix ? `Prefix ${values.prefix}` : "No prefix"]),
  check: (values) => {
    const check = newCheck();
    checkDelivery(values, LOG_ROWS, check);
    return check;
  },
};
