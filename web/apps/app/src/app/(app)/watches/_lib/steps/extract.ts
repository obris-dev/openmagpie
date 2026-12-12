import { ExtractConfigSchema, ExtractResultSchema } from "@magpie/schema";

import { FAILED, SKIPPED, STOPPED, WAITING, articleRead, done, sealed, yesNo, type NamedValue } from "./view";

/** What a run found for each field it looked for, null for one it didn't
 * find (an empty or blank value too: the engine returns "" for a field it
 * couldn't fill, and the server counts it as not filled).
 *
 * The run's own `extracted` keys ARE the fields it looked for: the engine
 * returns exactly the declared fields, "" for the unfilled ones, so a field
 * added to the step later isn't on an older run, and one removed still is.
 * The stored key order isn't kept, so they follow the step's field order
 * where they overlap, then any the step no longer has. */
function fieldValues(extracted: Record<string, string> | undefined, stepFields: { name: string }[]): NamedValue[] {
  const found = extracted ?? {};
  const names = Object.keys(found);
  // Own keys only: a field named like an Object built-in ("constructor",
  // "toString") isn't on the run just because every object inherits it.
  const ordered = [
    ...stepFields.map((field) => field.name).filter((name) => Object.hasOwn(found, name)),
    ...names.filter((name) => !stepFields.some((field) => field.name === name)),
  ];
  return ordered.map((name) => {
    const value = found[name];
    return { name, value: typeof value === "string" && value.trim() ? value : null };
  });
}

/** How many of its fields a run found, in words: "Found: 2 of 3", "All 3",
 * "None"; a one-field step says "Yes" / "No". */
function foundCount(found: number, of: number): string {
  if (of === 1) return found === 1 ? "Yes" : "No";
  if (found === 0) return "None";
  return found === of ? `All ${of}` : `${found} of ${of}`;
}

/** Extract: reads each post for the fields it names and adds them to it. */
export const EXTRACT_VIEW = sealed({
  label: "Extract",
  outcomes: [done("extracted"), STOPPED, FAILED, SKIPPED, WAITING],
  config: ExtractConfigSchema,
  facts: (c) => [
    c.fields.length === 1 ? "1 field" : `${c.fields.length} fields`,
    // A default isn't a fact worth a line: only switching it off shows.
    ...(c.fetch_external_content ? [] : ["Skips linked articles"]),
  ],
  body: (c) => ({ kind: "chips", items: c.fields.map((field) => field.name) }),
  settings: (c) => [
    { label: "Fields", list: c.fields.map((field) => ({ name: field.name, detail: field.description })) },
    ...(c.instructions.trim() ? [{ label: "Instructions", value: c.instructions.trim() }] : []),
    { label: "Reads linked articles", value: yesNo(c.fetch_external_content) },
    { label: "Model", value: c.engine?.model || "Server default" },
  ],
  result: ExtractResultSchema,
  // What it found for each field it looked for (`fieldValues`).
  note: (r, c) => {
    const values = fieldValues(r.extracted, c.fields);
    return values.some((field) => field.value !== null) ? { values } : "Found none of its fields";
  },
  // Every field it looked for with what it found (or not), how many it found,
  // and whether it read the linked article.
  decision: (r, c) => {
    const values = fieldValues(r.extracted, c.fields);
    const found = values.filter((field) => field.value !== null).length;
    const n = values.length;
    return {
      facts: [
        { label: "Found", value: foundCount(found, n) },
        ...articleRead(r.enrichment_status),
        // The model that read it (recorded from now on; older runs have none).
        ...(r.model ? [{ label: "Model", value: r.model }] : []),
      ],
      values,
    };
  },
});
