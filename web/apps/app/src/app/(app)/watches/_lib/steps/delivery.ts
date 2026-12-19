import { DeliveryCadenceSchema, type DeliveryCadence, type InputRef } from "@magpie/schema";

import { formatInterval } from "@/app/_lib/interval";
import type { StepSetting } from "./view";

type Cadenced = { delivery: DeliveryCadence; digest_interval_seconds: number };

/** Each cadence in plain words (no "digest" or "instant"), as a form offers
 * it: one at a time as items come, or batched on a timer. */
export const CADENCE_LABEL: Record<DeliveryCadence, string> = {
  instant: "As each post comes",
  digest: "In batches",
};

/** When a delivery goes out, in plain words: "As each post comes", or
 * "Every 1 h" for a batch on a timer. The step's other fact carries the verb
 * ("Sends title, url"). */
export function cadence(config: Cadenced): string {
  return isDigest(config) ? `Every ${formatInterval(config.digest_interval_seconds)}` : CADENCE_LABEL.instant;
}

/** A delivery that batches its posts on a timer. */
export function isDigest(config: Cadenced): boolean {
  return config.delivery === DeliveryCadenceSchema.enum.digest;
}

/** An input's source in words: the item field's name, or "company from
 * another step" (the step is named where the chain is known). */
/** A delivery step's saved resource as its row and Details say it: "To
 * Hiring alerts", or, when the server names none (it's gone), "To a saved
 * webhook" (`noun`). */
export function toResource(name: string | null, noun: string): string {
  return name ? `To ${name}` : `To ${noun}`;
}

export function inputSource(ref: InputRef): string {
  return typeof ref === "string" ? ref : `${ref.field} from another step`;
}

/** What an empty `fields` map sends, in words: the item as it came. */
export const WHOLE_ITEM = "The whole post";

/** The keys a delivery sends: its `fields` map's (empty sends the whole item). */
export function sentKeys(config: { fields?: Record<string, InputRef> }): string[] {
  return Object.keys(config.fields ?? {});
}

/** The keys a delivery sends, as a fact: "Sends title, url" (an empty list
 * sends the whole item: "Sends the whole post"). */
export function sends(verb: string, fields: string[] | undefined): string {
  return fields && fields.length > 0 ? `${verb} ${fields.join(", ")}` : `${verb} ${WHOLE_ITEM.toLowerCase()}`;
}

/** The same keys as a Details setting: each as a chip, or "The whole post". */
export function fieldsSetting(label: string, fields: string[] | undefined): StepSetting {
  return fields && fields.length > 0 ? { label, chips: fields } : { label, value: WHOLE_ITEM };
}

