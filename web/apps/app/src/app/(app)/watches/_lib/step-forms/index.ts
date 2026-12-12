import type { WatchActionKind } from "@magpie/schema";
import { formatCount } from "@magpie/ui";

import type { StepForm } from "./view";

export type { FormCheck, StepConfig, StepForm } from "./view";
export { FILTER_FIELD, FILTER_FORM, engineOf, engineValue, type FilterValues } from "./filter";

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
 * (`config.<field>`, or one nested in it: `config.engine.kind` under `engine`,
 * `config.fields[1].name` under `fields`), by field, and the first one no
 * field shows (the settings as a whole, a setting the form keeps but doesn't
 * show, the step's kind), for above the buttons, so a refusal is never
 * silent. */
export function stepFieldErrors(
  errors: Record<string, string>,
  shown: readonly string[],
): { fields: Record<string, string>; other: string | null } {
  const fields: Record<string, string> = {};
  let other: string | null = null;
  for (const [key, message] of Object.entries(errors)) {
    const setting = key.startsWith("config.") ? key.slice("config.".length) : null;
    const field =
      setting === null
        ? undefined
        : shown.find((name) => setting === name || setting.startsWith(`${name}.`) || setting.startsWith(`${name}[`));
    if (field) fields[field] ??= message;
    else other ??= message;
  }
  return { fields, other };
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
