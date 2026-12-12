import type { ExtractConfig } from "@magpie/schema";

import { engineOf, readLinkedChanged, savedModel, savedReadLinked } from "./engine";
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
export const FIELD_NAME_MAX = 64;
export const FIELD_DESCRIPTION_MAX = 256;
export const EXTRACT_INSTRUCTIONS_MAX = 2048;

/** The key a typed name is saved as, made the way GitHub names a repository:
 * lower case, spaces to `_`, accents dropped to their letter, anything else
 * left out, so every new key has one style ("Company" and "Company name" are
 * `company` and `company_name`; "Start - end" is `start_end`). "" when
 * nothing usable is left. A saved key is kept as it is (`rowKey`). */
export function fieldKey(typed: string): string {
  return typed
    .trim()
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/\s+/g, "_")
    .replace(/[^a-z0-9_-]/g, "")
    // A run of separators is one: `_` if it holds one, else `-`.
    .replace(/[_-]{2,}/g, (run) => (run.includes("_") ? "_" : "-"))
    .replace(/^[_-]+|[_-]+$/g, "")
    .slice(0, FIELD_NAME_MAX)
    // A cut can leave one at the end.
    .replace(/[_-]+$/, "");
}

/** One field as typed; `key` is the row's own (for React), never sent;
 * `saved` the key it was saved as, null for a new row. */
export type FieldRow = { key: string; name: string; description: string; saved: string | null };

/** An extract's form: its fields, the instructions for all of them, whether it
 * reads the page a post links to, and the model (empty for the server's). */
export type ExtractValues = { fields: FieldRow[]; instructions: string; readLinked: boolean; model: string };

let rowCount = 0;
/** A row, empty unless given what's typed; `saved`, the key of the saved
 * field it opens. */
export function fieldRow(
  field: { name: string; description: string } = { name: "", description: "" },
  saved: string | null = null,
): FieldRow {
  rowCount += 1;
  return { key: `row-${rowCount}`, name: field.name, description: field.description, saved };
}

/** The key a row is saved as: its saved key while its name is left as it was
 * (a step saved with `Company`, by the CLI or before keys had one style,
 * isn't renamed under what reads it), otherwise its name made a key. */
export function rowKey(row: FieldRow): string {
  const typed = row.name.trim();
  return row.saved !== null && typed === row.saved ? row.saved : fieldKey(typed);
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
  },
  empty: () => ({ fields: [fieldRow()], instructions: "", readLinked: true, model: "" }),
  fromConfig: (config) => ({
    fields: savedFields(config),
    instructions: typeof config.instructions === "string" ? config.instructions : "",
    readLinked: savedReadLinked(config),
    model: savedModel(config),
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
  }),
  changed: (values) => readLinkedChanged(values.readLinked),
  check: (values) => {
    const required: string[] = [];
    const problems: Record<string, string> = {};
    const keys = values.fields.map((row) => (row.name.trim() ? rowKey(row) : null));
    // Of rows saved as one key, the one that keeps it: a saved row left as it
    // was (nobody touched it, so it isn't the one to blame), else the first.
    const keeper = (key: string) => {
      const unchanged = keys.findIndex((other, index) => other === key && values.fields[index]!.saved === key);
      return unchanged >= 0 ? unchanged : keys.indexOf(key);
    };
    values.fields.forEach((row, index) => {
      // In the row's order (what to look for, then what to call it).
      if (!row.description.trim()) required.push(rowPath(index, ROW_PART.DESCRIPTION));
      const key = keys[index];
      if (key === null) required.push(rowPath(index, ROW_PART.NAME));
      else if (!key) problems[rowPath(index, ROW_PART.NAME)] = "Use letters a to z or numbers.";
      else if (keeper(key) !== index) problems[rowPath(index, ROW_PART.NAME)] = `Another field is saved as ${key}.`;
    });
    return { required, problems };
  },
};
