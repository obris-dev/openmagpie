import type { ExtractConfig } from "@magpie/schema";

import { CONNECTION_FIELD, engineOf, readLinkedChanged, savedConnection, savedModel, savedReadLinked } from "./engine";
import { newCheck } from "@/app/_lib/form-check";
import { nextRowKey } from "@/app/_lib/row-key";
import { checkNames, rowKey } from "./keys";
import type { StepConfig, StepForm } from "./view";

/** An extract's settings as the form sends them, keyed as the contract names
 * them; a field row's own settings live under `fields[i].name` /
 * `fields[i].description` (the server's error paths, and the drawer's). */
export const EXTRACT_FIELD = {
  FIELDS: "fields",
  INSTRUCTIONS: "instructions",
  READ_LINKED: "fetch_external_content",
  ENGINE: "engine",
} as const;

/** One field row's parts, as its error paths name them. */
export const ROW_PART = { NAME: "name", DESCRIPTION: "description" } as const;
type RowPart = (typeof ROW_PART)[keyof typeof ROW_PART];

/** Where row `index` sits, `fields[2]`, or its `part`, `fields[2].name`:
 * the server's own paths. */
export function rowPath(index: number, part?: RowPart): string {
  const row = `${EXTRACT_FIELD.FIELDS}[${index}]`;
  return part ? `${row}.${part}` : row;
}

/** The contract's bounds on an extract (`ExtractConfig`; a test holds each
 * to it): how many fields, a field's name (its result key, `extracted.<name>`,
 * a report column, so a slug: letters, digits, `_` and `-`) and description,
 * and the instructions. */
export const EXTRACT_MAX_FIELDS = 64;
export const FIELD_DESCRIPTION_MAX = 256;
export const EXTRACT_INSTRUCTIONS_MAX = 2048;

/** One field as typed; `key` is the row's own (for React), never sent;
 * `saved` the key it was saved as, null for a new row. */
export type FieldRow = { key: string; name: string; description: string; saved: string | null };

/** An extract's form: its fields, the instructions for all of them, whether it
 * reads the page a post links to, and the model (empty for the server's). */
export type ExtractValues = {
  fields: FieldRow[];
  instructions: string;
  readLinked: boolean;
  model: string;
  connectionId: string | null;
};

/** A row, empty unless given what's typed; `saved`, the key of the saved
 * field it opens. */
export function fieldRow(
  field: { name: string; description: string } = { name: "", description: "" },
  saved: string | null = null,
): FieldRow {
  return { key: nextRowKey("row"), name: field.name, description: field.description, saved };
}

function savedFields(config: StepConfig): FieldRow[] {
  const saved = Array.isArray(config.fields) ? config.fields : [];
  const fields = saved
    .filter((field): field is { name: unknown; description: unknown } => typeof field === "object" && field !== null)
    .map((field) => {
      const name = typeof field.name === "string" ? field.name : "";
      return fieldRow({ name, description: typeof field.description === "string" ? field.description : "" }, name);
    });
  // An extract always has a field to fill in.
  return fields.length ? fields : [fieldRow()];
}

export const EXTRACT_FORM: StepForm<ExtractValues, ExtractConfig> = {
  fields: Object.values(EXTRACT_FIELD),
  fieldOf: {
    fields: EXTRACT_FIELD.FIELDS,
    instructions: EXTRACT_FIELD.INSTRUCTIONS,
    readLinked: EXTRACT_FIELD.READ_LINKED,
    model: EXTRACT_FIELD.ENGINE,
    connectionId: EXTRACT_FIELD.ENGINE, // carried, never edited here: a refusal of it sits with Model
  },
  empty: () => ({ fields: [fieldRow()], instructions: "", readLinked: true, model: "", connectionId: null }),
  fromConfig: (config) => ({
    fields: savedFields(config),
    instructions: typeof config.instructions === "string" ? config.instructions : "",
    readLinked: savedReadLinked(config),
    model: savedModel(config),
    connectionId: savedConnection(config),
  }),
  toConfig: (values, prior: StepConfig = {}) => ({
    ...prior,
    [EXTRACT_FIELD.FIELDS]: values.fields.map((row) => ({
      name: rowKey(row),
      description: row.description.trim(),
    })),
    [EXTRACT_FIELD.INSTRUCTIONS]: values.instructions.trim(),
    [EXTRACT_FIELD.READ_LINKED]: values.readLinked,
    [EXTRACT_FIELD.ENGINE]: engineOf(values.model),
    [CONNECTION_FIELD]: values.connectionId,
  }),
  changed: (values) => readLinkedChanged(values.readLinked),
  check: (values) => {
    const check = newCheck();
    // The drawer focuses the first flagged box on the page, so order here
    // doesn't matter.
    values.fields.forEach((row, index) => {
      if (!row.description.trim()) check.required.push(rowPath(index, ROW_PART.DESCRIPTION));
    });
    checkNames(values.fields, (index) => rowPath(index, ROW_PART.NAME), check);
    return check;
  },
};
