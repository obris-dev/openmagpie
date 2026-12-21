import { DeliveryCadenceSchema, InputRefSchema, WatchActionKindSchema, type DeliveryCadence, type InputRef, type StepInputsResponse } from "@magpie/schema";
import { formatCount, type SearchGroup } from "@magpie/ui";

import { INTERVAL_UNIT, intervalAmountOf, secondsOf, type IntervalAmount } from "@/app/_lib/interval";

import { kindLabel, stepName } from "../steps";
import type { CheckInto } from "@/app/_lib/form-check";
import { nextRowKey } from "@/app/_lib/row-key";
import { checkNames, rowKey, type NamedRow } from "./keys";
import type { StepConfig } from "./view";


/** What the delivery steps' forms share. Every one: when it sends (the
 * cadence: `delivery`, `digest_interval_seconds`; `Cadence`, `cadenceOf`,
 * `cadenceConfig`, `checkCadence`) and which saved settings it can't show
 * (`unreadableDelivery`). Log and Webhook also: what they send, a map of a
 * typed name to an input (`fields`, the contract's `DeliveryItemFields`),
 * whose helpers take the map's name. A row's own messages live under
 * `<map>[i].name` (the form's check) or `<map>.<key>` (the server's, for the
 * row saved as that key). OpenBower's `columns` are keyed by its signal's
 * columns instead (`bower.ts`). */
/** The maps a delivery step sends, by the name its kind gives it in the
 * contract: Log's and Webhook's `fields` (`DeliveryItemFields`), OpenBower's
 * `columns`. */
export const DELIVERY_MAP = { FIELDS: "fields", COLUMNS: "columns" } as const;
export type DeliveryMap = (typeof DELIVERY_MAP)[keyof typeof DELIVERY_MAP];

export const DELIVERY_FIELD = {
  FIELDS: DELIVERY_MAP.FIELDS,
  DELIVERY: "delivery",
  EVERY: "digest_interval_seconds",
} as const;

/** The contract's bound on an input map (`fields`; a test holds it to it). */
export const DELIVERY_MAX_FIELDS = 128;

/** Where a step's columns are full (the list's last line), and the check's
 * problem past that. */
export const COLUMNS_FULL = `At most ${DELIVERY_MAX_FIELDS} columns`;

/** "+ Add a column"'s Add all: what the menu shows (what the search left),
 * up to the room the step has left. */
export function addAllColumns(shown: number, room: number): string {
  return shown <= room
    ? `Add all ${formatCount(shown)} ${shown === 1 ? "column" : "columns"}`
    : `Add ${formatCount(room)} (a step holds at most ${DELIVERY_MAX_FIELDS} columns)`;
}

/** What a new delivery step sends before anything is picked, and when: the
 * item's `title` and `url` (every item has them), in batches every 15
 * minutes. */
export const START_FIELDS = ["title", "url"] as const;
export const START_EVERY: IntervalAmount = { amount: "15", unit: INTERVAL_UNIT.MINUTES };

/** The batches the server takes (`DIGEST_MIN_INTERVAL_SECONDS`,
 * `DIGEST_MAX_INTERVAL_SECONDS`): 1 minute to 7 days. */
export const DIGEST_MIN_SECONDS = 60;
export const DIGEST_MAX_SECONDS = 7 * 86_400;

const CADENCE = DeliveryCadenceSchema.enum;

/** One row: the name it's sent under (`name`, as typed; `saved` the key it
 * was saved as, null for a new row) and where its value comes from
 * (`source`, an item field or another step's output). `key` is the row's own
 * (for React), never sent. */
export type InputRow = NamedRow & { key: string; source: InputRef };

/** When a delivery step sends: each item as it comes, or in batches every
 * `every`. Every delivery kind has it, whatever its map's rows are. */
export type Cadence = {
  delivery: DeliveryCadence;
  every: IntervalAmount;
};

/** What a delivery step sends and when, as its form holds them. */
export type DeliveryValues = Cadence & { rows: InputRow[] };

/** Where row `index`'s name sits in map `map`: `fields[2].name`. */
export function mapRowPath(map: DeliveryMap, index: number): string {
  return `${map}[${index}].name`;
}

/** Whether two inputs name the same thing. */
export function sameSource(a: InputRef, b: InputRef): boolean {
  if (typeof a === "string" || typeof b === "string") return a === b;
  return a.step === b.step && a.field === b.field;
}

/** The name a source's row starts with: its field's name. */
export function sourceField(source: InputRef): string {
  return typeof source === "string" ? source : source.field;
}

/** A row taking `source`, named for it unless `name` says otherwise; `saved`,
 * the key of the saved entry it opens. */
export function inputRow(source: InputRef, name: string = sourceField(source), saved: string | null = null): InputRow {
  return { key: nextRowKey("input"), name, source, saved };
}

/** The heading the item's own fields are listed under. */
export const ITEM_FIELDS_HEADING = "The post";

/** Another step as the app names it, "Step 2: Extract" (a plugin's kind as
 * itself), numbered as the chain will be once this step is saved: a new step
 * going in at `insertAt` (its 0-based place) moves the ones from there down
 * one; `null` when editing, where nothing moves. */
export function stepHeading(step: { rank: number; kind: string }, insertAt: number | null): string {
  const known = WatchActionKindSchema.safeParse(step.kind);
  // Only an API from before the order rule lists a step at or after a new one's place.
  const moved = insertAt !== null && step.rank >= insertAt ? 1 : 0;
  return stepName(step.rank + 1 + moved, known.success ? kindLabel(known.data) : step.kind);
}

/** What "+ Add a field" offers: the item's fields, then each step's outputs
 * under its heading, leaving out what a row already takes. */
export function inputGroups(
  inputs: StepInputsResponse,
  rows: readonly { source: InputRef }[],
  insertAt: number | null,
): SearchGroup<InputRef>[] {
  const unused = (source: InputRef) => !rows.some((row) => sameSource(row.source, source));
  const item: SearchGroup<InputRef> = {
    heading: ITEM_FIELDS_HEADING,
    items: (inputs.item ?? []).map((option): InputRef => option.field).filter(unused),
  };
  const steps = (inputs.steps ?? []).map(
    (step): SearchGroup<InputRef> => ({
      heading: stepHeading(step, insertAt),
      items: (step.fields ?? []).map((field): InputRef => ({ step: step.step, field })).filter(unused),
    }),
  );
  return [item, ...steps].filter((group) => group.items.length > 0);
}

/** Where a row's value comes from, in words: the field, and for another
 * step's output that step's heading ("Step 1: Extract"), or "Another step"
 * once the steps are known and it isn't among them (it's gone). Nothing for
 * the step while they load, or when they couldn't be read. */
export function sourceLabel(
  source: InputRef,
  inputs: StepInputsResponse | null,
  insertAt: number | null,
): { field: string; step: string | null } {
  if (typeof source === "string") return { field: source, step: null };
  if (!inputs) return { field: source.field, step: null };
  const step = inputs.steps?.find((option) => option.step === source.step);
  return { field: source.field, step: step ? stepHeading(step, insertAt) : "Another step" };
}

function savedRows(config: StepConfig, map: DeliveryMap): InputRow[] {
  const saved = config[map];
  if (typeof saved !== "object" || saved === null || Array.isArray(saved)) return [];
  return Object.entries(saved).flatMap(([key, source]) => {
    if (typeof source === "string") return [inputRow(source, key, key)];
    if (typeof source === "object" && source !== null && "step" in source && "field" in source) {
      const { step, field } = source as { step: unknown; field: unknown };
      if (typeof step === "string" && typeof field === "string") return [inputRow({ step, field }, key, key)];
    }
    return [];
  });
}

/** What of a saved delivery step's settings the form can't show: a cadence
 * it doesn't know (`Delivery`), or a map that isn't one, or an entry in it
 * that isn't an input it can read (`mapLabel`, the list's heading). */
export function unreadableDelivery(config: StepConfig, map: DeliveryMap, mapLabel: string): string[] {
  const unreadable: string[] = [];
  const cadence = config[DELIVERY_FIELD.DELIVERY];
  if (cadence !== undefined && !DeliveryCadenceSchema.safeParse(cadence).success) unreadable.push("Delivery");
  const saved = config[map];
  const isMap = typeof saved === "object" && saved !== null && !Array.isArray(saved);
  if (saved !== undefined && (!isMap || Object.values(saved).some((entry) => !InputRefSchema.safeParse(entry).success))) {
    unreadable.push(mapLabel);
  }
  return unreadable;
}

/** A new delivery step's rows and cadence. */
export function startDelivery(): DeliveryValues {
  return { rows: START_FIELDS.map((field) => inputRow(field)), delivery: CADENCE.digest, every: START_EVERY };
}

/** A saved delivery step's cadence. */
export function cadenceOf(config: StepConfig): Cadence {
  const seconds = typeof config[DELIVERY_FIELD.EVERY] === "number" ? (config[DELIVERY_FIELD.EVERY] as number) : 0;
  return {
    delivery: config[DELIVERY_FIELD.DELIVERY] === CADENCE.digest ? CADENCE.digest : CADENCE.instant,
    every: seconds > 0 ? intervalAmountOf(seconds) : START_EVERY,
  };
}

/** The settings for when it's sent: no interval unless batched. */
export function cadenceConfig(values: Cadence) {
  return {
    [DELIVERY_FIELD.DELIVERY]: values.delivery,
    [DELIVERY_FIELD.EVERY]: values.delivery === CADENCE.digest ? (secondsOf(values.every) ?? 0) : 0,
  };
}

/** A batch interval the server takes. */
export function checkCadence(values: Cadence, check: CheckInto): void {
  if (values.delivery !== CADENCE.digest) return;
  const seconds = secondsOf(values.every);
  if (seconds === null || seconds < DIGEST_MIN_SECONDS || seconds > DIGEST_MAX_SECONDS) {
    check.problems[DELIVERY_FIELD.EVERY] = "Choose between 1 minute and 7 days.";
  }
}

/** A saved delivery step's rows (from map `map`) and cadence. */
export function deliveryOf(config: StepConfig, map: DeliveryMap): DeliveryValues {
  return { rows: savedRows(config, map), ...cadenceOf(config) };
}

/** The settings for what's sent (as map `map`) and when. The map is always
 * sent, `{}` with no rows: a save without it reads as a client too old to
 * know the map (refused, `client_outdated`). */
export function deliveryConfig(values: DeliveryValues, map: DeliveryMap) {
  return {
    [map]: Object.fromEntries(values.rows.map((row) => [rowKey(row), row.source])),
    ...cadenceConfig(values),
  };
}

/** The rows' names, and a batch interval the server takes. */
export function checkDelivery(
  values: DeliveryValues,
  map: DeliveryMap,
  check: CheckInto,
): void {
  checkNames(values.rows, (index) => mapRowPath(map, index), check);
  checkCadence(values, check);
}
