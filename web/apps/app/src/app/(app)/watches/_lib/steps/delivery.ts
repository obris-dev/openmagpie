import { DeliveryCadenceSchema, type DeliveryCadence } from "@magpie/schema";

import { formatInterval } from "@/app/_lib/interval";
import type { StepSetting } from "./view";

type Cadenced = { delivery: DeliveryCadence; digest_interval_seconds: number };

/** When a delivery goes out, in plain words (no "digest" or "instant"):
 * "As each post comes", or "Every 1 h" for a batch on a timer. The step's
 * other fact carries the verb ("Sends title, url"). */
export function cadence(config: Cadenced): string {
  return isDigest(config) ? `Every ${formatInterval(config.digest_interval_seconds)}` : "As each post comes";
}

/** A delivery that batches its posts on a timer. */
export function isDigest(config: Cadenced): boolean {
  return config.delivery === DeliveryCadenceSchema.enum.digest;
}

/** Which item fields a delivery sends, as a fact: "Sends title, url" (an
 * empty list sends them all: "Sends every field"). */
export function sends(verb: string, fields: string[] | undefined): string {
  return fields && fields.length > 0 ? `${verb} ${fields.join(", ")}` : `${verb} every field`;
}

/** The same fields as a Details setting: each as a chip (extract's fields
 * look), or "Every field". */
export function fieldsSetting(label: string, fields: string[] | undefined): StepSetting {
  return fields && fields.length > 0 ? { label, chips: fields } : { label, value: "Every field" };
}

