import type { WatchActionKind } from "@magpie/schema";
import { formatCount } from "@magpie/ui";

import type { StepForm } from "./view";

export type { FormCheck, StepConfig, StepForm } from "./view";
export { engineOf, engineValue } from "./engine";
export { FILTER_FIELD, FILTER_FORM, type FilterValues } from "./filter";
export {
  EXTRACT_FIELD,
  EXTRACT_FORM,
  EXTRACT_INSTRUCTIONS_MAX,
  EXTRACT_MAX_FIELDS,
  FIELD_DESCRIPTION_MAX,
  ROW_PART,
  fieldRow,
  rowPath,
  type ExtractValues,
  type FieldRow,
} from "./extract";
export { FIELD_NAME_MAX, checkNames, fieldKey, rowKey, type NamedRow } from "./keys";
export {
  LOG_FIELD,
  LOG_FORM,
  LOG_MAX_FIELDS,
  LOG_PREFIX,
  LOG_START_EVERY,
  LOG_START_FIELDS,
  ITEM_FIELDS_HEADING,
  inputGroups,
  inputRow,
  logRowPath,
  sameSource,
  savedRowError,
  sourceField,
  sourceLabel,
  stepHeading,
  type InputRow,
  type LogValues,
} from "./log";

/** How many steps a watch holds: the server's `PATH_MAX_ACTIONS` (the
 * contract's `WatchInput.actions` max, which a test holds this to). */
export const PATH_MAX_ACTIONS = 128;

/** The line under a kind in the Add a step menu while it has no form. */
export const NOT_AVAILABLE_YET = "Not available yet";

/** The fields whose values differ between `before` and `after`. */
export function editedFields<D>(form: Pick<StepForm<D, unknown>, "fieldOf">, before: D, after: D): string[] {
  const keys = Object.keys(form.fieldOf) as (keyof D)[];
  return keys.filter((key) => before[key] !== after[key]).map((key) => form.fieldOf[key]);
}

/** Every built-in kind in the order the Add a step menu lists them, with the
 * line under its name. Typed over the generated kind enum, so a kind added to
 * the contract fails the type check here until it's listed. Which ones have a
 * form yet is the form registry's (`_components/step-forms`). */
export const STEP_KINDS: Record<WatchActionKind, { description: string; noun: string; one: string }> = {
  semantic_filter: { description: "Keep the posts that match what you describe", noun: "filter", one: "a filter" },
  extract: { description: "Pull named fields out of each post", noun: "extract step", one: "an extract step" },
  webhook: { description: "Send each post to a URL", noun: "webhook", one: "a webhook" },
  bower: { description: "Send each post to an OpenBower signal", noun: "OpenBower step", one: "an OpenBower step" },
  log: { description: "Write each post to the server log", noun: "log step", one: "a log step" },
};

/** A refused step save's messages: those under a setting the form shows
 * (`config.<field>`), by field, and the first one no field shows (the
 * settings as a whole, a setting the form keeps but doesn't show, the step's
 * kind), for above the buttons, so a refusal is never silent. One nested in a
 * field folds to it (`config.engine.kind` under `engine`); one in a row of a
 * list keeps its row's path (`config.fields[1].name` under `fields[1].name`),
 * so it lands on that row; one in an entry of a map (`maps`: the server names
 * the entry by its key, `config.fields.who.[key]`) keeps its whole path, so
 * the form finds the row saved as that key. */
export function stepFieldErrors(
  errors: Record<string, string>,
  shown: readonly string[],
  maps: readonly string[] = [],
): { fields: Record<string, string>; other: string | null } {
  const fields: Record<string, string> = {};
  let other: string | null = null;
  for (const [key, message] of Object.entries(errors)) {
    const setting = key.startsWith("config.") ? key.slice("config.".length) : null;
    const field =
      setting === null
        ? undefined
        : shown.find((name) => setting === name || setting.startsWith(`${name}.`) || setting.startsWith(`${name}[`));
    const kept = field !== undefined && setting !== null && (setting.startsWith(`${field}[`) || (maps.includes(field) && setting !== field));
    if (field && setting !== null) fields[kept ? setting : field] ??= message;
    else other ??= message;
  }
  return { fields, other };
}

/** The messages left once `edited` fields change: an edit clears its field's
 * own and every one inside it (a row of a list, a nested setting), as they
 * were about the old value. */
export function withoutEdited(errors: Record<string, string>, edited: readonly string[]): Record<string, string> {
  const inside = (key: string, field: string) => key === field || key.startsWith(`${field}[`) || key.startsWith(`${field}.`);
  return Object.fromEntries(Object.entries(errors).filter(([key]) => !edited.some((field) => inside(key, field))));
}

/** Where a new step goes: before step `n` (1-based) is rank `n - 1`; none
 * appends it. */
export function insertRank(before: number | null): number | undefined {
  return before === null ? undefined : before - 1;
}

/** What removing a step takes with it: its waiting posts, which won't be
 * processed (its finished runs stay), and the steps after it, which move up;
 * `waiting` is null when the counts couldn't be read. */
export function removeNote(waiting: number | null, { last }: { last: boolean }): string {
  const parts = [];
  if (waiting) parts.push(`Its ${formatCount(waiting)} waiting ${waiting === 1 ? "post" : "posts"} won't be processed.`);
  if (!last) parts.push("The steps after it move up.");
  return parts.length ? parts.join(" ") : "Posts stop going through it.";
}
