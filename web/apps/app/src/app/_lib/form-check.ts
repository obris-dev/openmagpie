/** What a form's values need before it can save: `required` names the fields
 * still empty (each says "Required" under it once Save is pressed, or what
 * `said` gives for it: a list that needs a part says which, "Add at least one
 * column."), `problems` the values that don't fit, by field (said under the
 * field as typed). */
export type FormCheck = {
  required: string[];
  problems: Partial<Record<string, string>>;
  said?: Partial<Record<string, string>>;
};

/** A check being filled in, row by row (the shared row checks write into it). */
export type CheckInto = { required: string[]; problems: Record<string, string>; said?: Record<string, string> };

/** An empty check to fill. */
export function newCheck(): CheckInto {
  return { required: [], problems: {} };
}

/** The first message at `path` or inside it (`fields[1].input`,
 * `fields[1].input.step_output.field`). */
export function errorUnder(errors: Partial<Record<string, string>>, path: string): string | undefined {
  return Object.entries(errors).find(([at]) => at === path || at.startsWith(`${path}.`))?.[1];
}

/** The server's messages for map `map`'s entry `key` (`fields.who`,
 * `fields.who.[key]`, `fields.who.step_output.field`), first one. */
export function savedEntryError(errors: Partial<Record<string, string>>, map: string, key: string): string | undefined {
  return errorUnder(errors, `${map}.${key}`);
}

/** The messages left once `edited` fields change: an edit clears its field's
 * own and every one inside it (a row of a list, a nested setting), as they
 * were about the old value. */
export function withoutEdited(errors: Record<string, string>, edited: readonly string[]): Record<string, string> {
  const inside = (key: string, field: string) => key === field || key.startsWith(`${field}[`) || key.startsWith(`${field}.`);
  return Object.fromEntries(Object.entries(errors).filter(([key]) => !edited.some((field) => inside(key, field))));
}

/** A refusal split for a form: the messages a field shows (`shows`), under
 * it, and the footer's line (the first message no field shows; the
 * response's own message when it named no field; none when each one has a
 * field). */
export function splitRefusalBy(
  fields: Record<string, string>,
  message: string,
  shows: (key: string) => boolean,
): { fields: Record<string, string>; footer: string } {
  const entries = Object.entries(fields);
  return {
    fields: Object.fromEntries(entries.filter(([key]) => shows(key))),
    footer: entries.find(([key]) => !shows(key))?.[1] ?? (entries.length ? "" : message),
  };
}
