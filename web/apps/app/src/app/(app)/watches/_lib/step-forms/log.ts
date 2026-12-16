import { DeliveryCadenceSchema, WatchActionKindSchema, type DeliveryCadence, type InputRef, type LogConfig, type StepInputsResponse } from "@magpie/schema";
import type { SearchGroup } from "@magpie/ui";

import { INTERVAL_UNIT, intervalAmountOf, secondsOf, type IntervalAmount } from "@/app/_lib/interval";

import { kindLabel, stepName } from "../steps";
import { checkNames, rowKey, type NamedRow } from "./keys";
import type { StepConfig, StepForm } from "./view";

/** A log step's settings as the form sends them, keyed as the contract names
 * them. A row's own messages live under `fields[i].name` (the form's check)
 * or `fields.<key>` (the server's, for the row saved as that key). */
export const LOG_FIELD = {
  FIELDS: "fields",
  DELIVERY: "delivery",
  EVERY: "digest_interval_seconds",
  PREFIX: "prefix",
} as const;

/** The contract's bound on an input map (`LogConfig.fields`; a test holds it
 * to it). */
export const LOG_MAX_FIELDS = 128;

/** What a new log step writes before anything is picked, and its cadence: the
 * item's `title` and `url` (every item has them), a digest every 15 minutes. */
export const LOG_START_FIELDS = ["title", "url"] as const;
export const LOG_START_EVERY: IntervalAmount = { amount: "15", unit: INTERVAL_UNIT.MINUTES };
export const LOG_PREFIX = "[watch]";

/** The digests the server takes (`DIGEST_MIN_INTERVAL_SECONDS`,
 * `DIGEST_MAX_INTERVAL_SECONDS`): 1 minute to 7 days. */
export const DIGEST_MIN_SECONDS = 60;
export const DIGEST_MAX_SECONDS = 7 * 86_400;

const CADENCE = DeliveryCadenceSchema.enum;

/** One row: the name it's written under (`name`, as typed; `saved` the key it
 * was saved as, null for a new row) and where its value comes from
 * (`source`, an item field or another step's output). `key` is the row's own
 * (for React), never sent. */
export type InputRow = NamedRow & { key: string; source: InputRef };

/** A log step's form: its rows, its cadence and prefix. */
export type LogValues = {
  rows: InputRow[];
  delivery: DeliveryCadence;
  every: IntervalAmount;
  prefix: string;
};

/** Where row `index`'s name sits: `fields[2].name`. */
export function logRowPath(index: number): string {
  return `${LOG_FIELD.FIELDS}[${index}].name`;
}

/** The server's messages for the row saved as `key` (`fields.who`,
 * `fields.who.[key]`, `fields.who.step_output.field`), first one. */
export function savedRowError(errors: Partial<Record<string, string>>, key: string): string | undefined {
  const own = `${LOG_FIELD.FIELDS}.${key}`;
  const found = Object.entries(errors).find(([path]) => path === own || path.startsWith(`${own}.`));
  return found?.[1];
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

let rowCount = 0;
/** A row taking `source`, named for it unless `name` says otherwise; `saved`,
 * the key of the saved entry it opens. */
export function inputRow(source: InputRef, name: string = sourceField(source), saved: string | null = null): InputRow {
  rowCount += 1;
  return { key: `input-${rowCount}`, name, source, saved };
}

/** The heading the item's own fields are listed under. */
export const ITEM_FIELDS_HEADING = "The post";

/** Another step as the app names it, "Step 2: Extract" (a plugin's kind as
 * itself), numbered as the chain will be once this step is saved: a new step
 * going in at `insertAt` (its 0-based place) moves the ones from there down
 * one; `null` when editing, where nothing moves. */
export function stepHeading(step: { rank: number; kind: string }, insertAt: number | null): string {
  const known = WatchActionKindSchema.safeParse(step.kind);
  const moved = insertAt !== null && step.rank >= insertAt ? 1 : 0;
  return stepName(step.rank + 1 + moved, known.success ? kindLabel(known.data) : step.kind);
}

/** What "+ Add a field" offers: the item's fields, then each step's outputs
 * under its heading, leaving out what a row already takes. */
export function inputGroups(
  inputs: StepInputsResponse,
  rows: readonly InputRow[],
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

function savedRows(config: StepConfig): InputRow[] {
  const saved = config.fields;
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

export const LOG_FORM: StepForm<LogValues, LogConfig> = {
  fields: Object.values(LOG_FIELD),
  maps: [LOG_FIELD.FIELDS],
  fieldOf: {
    rows: LOG_FIELD.FIELDS,
    delivery: LOG_FIELD.DELIVERY,
    every: LOG_FIELD.EVERY,
    prefix: LOG_FIELD.PREFIX,
  },
  empty: () => ({
    rows: LOG_START_FIELDS.map((field) => inputRow(field)),
    delivery: CADENCE.digest,
    every: LOG_START_EVERY,
    prefix: LOG_PREFIX,
  }),
  fromConfig: (config) => {
    const seconds = typeof config.digest_interval_seconds === "number" ? config.digest_interval_seconds : 0;
    return {
      rows: savedRows(config),
      delivery: config.delivery === CADENCE.digest ? CADENCE.digest : CADENCE.instant,
      every: seconds > 0 ? intervalAmountOf(seconds) : LOG_START_EVERY,
      prefix: typeof config.prefix === "string" ? config.prefix : LOG_PREFIX,
    };
  },
  toConfig: (values, prior: StepConfig = {}) => ({
    ...prior,
    // Always sent, `{}` with no rows: a save without it reads as a client
    // too old to know the map (refused, `client_outdated`).
    [LOG_FIELD.FIELDS]: Object.fromEntries(values.rows.map((row) => [rowKey(row), row.source])),
    [LOG_FIELD.DELIVERY]: values.delivery,
    [LOG_FIELD.EVERY]: values.delivery === CADENCE.digest ? (secondsOf(values.every) ?? 0) : 0,
    [LOG_FIELD.PREFIX]: values.prefix,
  }),
  changed: (values) => (values.prefix === LOG_PREFIX ? [] : [values.prefix ? `Prefix ${values.prefix}` : "No prefix"]),
  check: (values) => {
    const required: string[] = [];
    const problems: Record<string, string> = {};
    checkNames(values.rows, logRowPath, { required, problems });
    if (values.delivery === CADENCE.digest) {
      const seconds = secondsOf(values.every);
      if (seconds === null || seconds < DIGEST_MIN_SECONDS || seconds > DIGEST_MAX_SECONDS) {
        problems[LOG_FIELD.EVERY] = "Choose between 1 minute and 7 days.";
      }
    }
    return { required, problems };
  },
};
