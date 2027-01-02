import { DeliveryCadenceSchema, InputRefSchema, WatchActionKindSchema, type DeliveryCadence, type InputRef, type StepInputsResponse } from "@magpie/schema";
import { formatCount, type SearchGroup } from "@magpie/ui";

import { INTERVAL_UNIT, intervalAmountOf, secondsOf, type IntervalAmount } from "@/app/_lib/interval";

import { WHOLE_ITEM, kindLabel, stepName } from "../steps";
import { errorUnder, savedEntryError, type CheckInto } from "@/app/_lib/form-check";
import { nextRowKey } from "@/app/_lib/row-key";
import { checkLabels, checkNames, rowKey, rowLabel, type NamedRow } from "./keys";
import type { StepConfig } from "./view";


/** What the delivery steps' forms share. Every one: when it sends (the
 * cadence: `delivery`, `digest_interval_seconds`; `Cadence`, `cadenceOf`,
 * `cadenceConfig`, `checkCadence`) and which saved settings it can't show
 * (`unreadableDelivery`). And what it sends, its rows, described by its
 * kind's one `RowsSpec` that every helper over them takes whole: a map of a
 * typed name made a key to an input (Log's and Webhook's `fields`, the
 * contract's `DeliveryItemFields`; OpenBower's `columns`, keyed by its
 * signal's columns, `bower.ts`), or a list of lines labelled as typed
 * (Slack's `fields`). A map row's own messages live under `<map>[i].name`
 * (the form's check) or `<map>.<key>` (the server's, for the row saved as
 * that key); a list row's under `<list>[i].label` and `<list>[i].input`
 * (both sides'). */
/** The rows a delivery step sends, by the name its kind gives them in the
 * contract: Log's, Webhook's and Slack's `fields`, OpenBower's `columns`. */
export const DELIVERY_MAP = { FIELDS: "fields", COLUMNS: "columns" } as const;
export type DeliveryMap = (typeof DELIVERY_MAP)[keyof typeof DELIVERY_MAP];

export const DELIVERY_FIELD = {
  FIELDS: DELIVERY_MAP.FIELDS,
  DELIVERY: "delivery",
  EVERY: "digest_interval_seconds",
} as const;

/** How a delivery step keeps its rows: a map keyed by each row's name made
 * a key (Log's and Webhook's `fields`: `{"company": <input>}`), or a list of
 * lines labelled as typed (Slack's `fields`: `[{"label": "Company",
 * "input": <input>}]`). */
export const ROW_SHAPE = { MAP: "map", LIST: "list" } as const;
export type RowShape = (typeof ROW_SHAPE)[keyof typeof ROW_SHAPE];

/** A saved list's entry: a label and an input. */
export type ListEntry = { label: string; input: InputRef };

/** The contract's schema of a list's entry (Slack's `SlackFieldSchema`). */
export type ListEntrySchema = {
  safeParse: (value: unknown) => { success: true; data: ListEntry } | { success: false };
};

/** A delivery kind's rows, handed whole to every helper that reads or writes
 * them: their name in its settings (`field`), the heading they're listed
 * under, and how they're kept (`shape`, a list with its entry's schema). */
export type RowsSpec = { field: DeliveryMap; heading: string } & (
  | { shape: typeof ROW_SHAPE.MAP }
  | { shape: typeof ROW_SHAPE.LIST; entry: ListEntrySchema }
);

/** How the list of rows (`InputRowsField`) names a row: as one and as many
 * ("field", "fields"; "line", "lines"), and the heading of the box it's
 * named in ("Name", "Label"). */
export type RowWords = { one: string; many: string; second: string };

/** A kind's rows as the list of them edits them: also how many it takes
 * (`max`), what no rows sends (`empty`) and its words. */
export type InputRowsSpec = RowsSpec & { max: number; empty: string; words: RowWords };

/** How rows kept as a map are named: fields, each with a name. */
export const MAP_ROW_WORDS: RowWords = { one: "field", many: "fields", second: "Name" };

/** A kind's rows kept as a map of named inputs (Log's, Webhook's), under
 * `heading`: up to the contract's bound, the whole post with none. */
export function mapRows(field: DeliveryMap, heading: string): InputRowsSpec {
  return { field, heading, shape: ROW_SHAPE.MAP, max: DELIVERY_MAX_FIELDS, empty: WHOLE_ITEM, words: MAP_ROW_WORDS };
}

/** A list row's parts, as the contract names them. */
export const LIST_PART = { LABEL: "label", INPUT: "input" } as const;
export type ListPart = (typeof LIST_PART)[keyof typeof LIST_PART];

/** Where row `index`'s `part` sits in list `list`: `fields[2].label`. */
export function listRowPath(list: DeliveryMap, index: number, part: ListPart = LIST_PART.LABEL): string {
  return `${list}[${index}].${part}`;
}

/** Where row `index`'s name (a map's) or label (a list's) sits. */
export function deliveryRowPath(spec: RowsSpec, index: number): string {
  switch (spec.shape) {
    case ROW_SHAPE.MAP:
      return mapRowPath(spec.field, index);
    case ROW_SHAPE.LIST:
      return listRowPath(spec.field, index);
    default:
      return unknownShape(spec);
  }
}

/** A row shape no branch handles: a mistake here, said loudly. */
export function unknownShape(spec: never): never {
  throw new Error(`No rows of shape ${String((spec as { shape: unknown }).shape)}`);
}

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

/** A saved step's rows, each named or labelled as saved: an entry the form
 * can't read is left out (`unreadableDelivery` names it). */
function rowsOf(config: StepConfig, spec: RowsSpec): InputRow[] {
  switch (spec.shape) {
    case ROW_SHAPE.MAP:
      return savedRows(config, spec.field);
    case ROW_SHAPE.LIST:
      return listRows(config, spec.field, spec.entry);
    default:
      return unknownShape(spec);
  }
}

/** A saved list's rows, each labelled as saved (and kept so while left as
 * it was, `rowLabel`). */
function listRows(config: StepConfig, list: DeliveryMap, entry: ListEntrySchema): InputRow[] {
  const saved = config[list];
  if (!Array.isArray(saved)) return [];
  return saved.flatMap((one) => {
    const line = entry.safeParse(one);
    return line.success ? [inputRow(line.data.input, line.data.label, line.data.label)] : [];
  });
}

/** The settings for the rows: a map by each row's key, or a list of each
 * row's label, in order. Always sent, `{}` or `[]` with no rows: a save
 * without them reads as a client too old to know them (refused,
 * `client_outdated`). */
function rowsConfig(rows: readonly InputRow[], spec: RowsSpec) {
  switch (spec.shape) {
    case ROW_SHAPE.MAP:
      return { [spec.field]: Object.fromEntries(rows.map((row) => [rowKey(row), row.source])) };
    case ROW_SHAPE.LIST:
      return { [spec.field]: rows.map((row) => ({ label: rowLabel(row), input: row.source })) };
    default:
      return unknownShape(spec);
  }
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
 * it doesn't know (`Delivery`), or rows that aren't of their shape, or an
 * entry in them that the form can't read (named by their heading). */
export function unreadableDelivery(config: StepConfig, spec: RowsSpec): string[] {
  const unreadable: string[] = [];
  const cadence = config[DELIVERY_FIELD.DELIVERY];
  if (cadence !== undefined && !DeliveryCadenceSchema.safeParse(cadence).success) unreadable.push("Delivery");
  const saved = config[spec.field];
  if (saved !== undefined && !readableRows(saved, spec)) unreadable.push(spec.heading);
  return unreadable;
}

/** Whether saved rows are of their shape, with every entry one the form can
 * read. */
function readableRows(saved: unknown, spec: RowsSpec): boolean {
  switch (spec.shape) {
    case ROW_SHAPE.LIST:
      return Array.isArray(saved) && saved.every((entry) => spec.entry.safeParse(entry).success);
    case ROW_SHAPE.MAP:
      return (
        typeof saved === "object" &&
        saved !== null &&
        !Array.isArray(saved) &&
        Object.values(saved).every((entry) => InputRefSchema.safeParse(entry).success)
      );
    default:
      return unknownShape(spec);
  }
}

/** A new delivery step's rows and cadence. */
export function startDelivery(): DeliveryValues {
  return { rows: START_FIELDS.map((field) => inputRow(field)), ...startCadence() };
}

/** When a new delivery step of any kind sends: in batches every 15 minutes. */
export function startCadence(): Cadence {
  return { delivery: CADENCE.digest, every: START_EVERY };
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

/** A saved delivery step's rows and cadence. */
export function deliveryOf(config: StepConfig, spec: RowsSpec): DeliveryValues {
  return { rows: rowsOf(config, spec), ...cadenceOf(config) };
}

/** The settings for what's sent (`rowsConfig`) and when. */
export function deliveryConfig(values: DeliveryValues, spec: RowsSpec) {
  return { ...rowsConfig(values.rows, spec), ...cadenceConfig(values) };
}

/** Each row's name (a map's: it makes a key) or label (a list's: saved as
 * typed), and a batch interval the server takes. */
export function checkDelivery(values: DeliveryValues, spec: InputRowsSpec, check: CheckInto): void {
  switch (spec.shape) {
    case ROW_SHAPE.MAP:
      checkNames(values.rows, (index) => deliveryRowPath(spec, index), check);
      break;
    case ROW_SHAPE.LIST:
      checkLabels(values.rows, (index) => deliveryRowPath(spec, index), spec.words.one, check);
      break;
    default:
      unknownShape(spec);
  }
  checkCadence(values, check);
}

/** Row `index`'s message: under its name, or for a map the server's under
 * the key it was saved as, for a list the server's under the line (its
 * input's, with the kind of input in its path: `fields[1].input.item_field`). */
export function rowErrorOf(
  errors: Partial<Record<string, string>>,
  spec: InputRowsSpec,
  index: number,
  row: InputRow,
): string | undefined {
  const own = errors[deliveryRowPath(spec, index)];
  switch (spec.shape) {
    case ROW_SHAPE.MAP:
      return own ?? savedEntryError(errors, spec.field, rowKey(row));
    case ROW_SHAPE.LIST:
      return (
        own ??
        errorUnder(errors, listRowPath(spec.field, index, LIST_PART.INPUT)) ??
        errorUnder(errors, `${spec.field}[${index}]`)
      );
    default:
      return unknownShape(spec);
  }
}
