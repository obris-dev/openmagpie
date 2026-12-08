import { ExtractConfigSchema, ExtractResultSchema } from "@magpie/schema";

import { FAILED, SKIPPED, STOPPED, WAITING, articleRead, done, sealed, yesNo, type NamedValue } from "./view";

/** What a run found for each of the step's fields, in the step's own order
 * (the stored result's key order isn't kept); null for one it didn't find. */
function fieldValues(extracted: Record<string, string> | undefined, fields: { name: string }[]): NamedValue[] {
  const found = extracted ?? {};
  return fields.map((field) => ({ name: field.name, value: found[field.name] ?? null }));
}

/** Extract: reads each post for the fields it names and adds them to it. */
export const EXTRACT_VIEW = sealed({
  label: "Extract",
  outcomes: [done("extracted"), STOPPED, FAILED, SKIPPED, WAITING],
  config: ExtractConfigSchema,
  facts: (c) => [
    c.fields.length === 1 ? "1 field" : `${c.fields.length} fields`,
    ...(c.fetch_external_content ? ["Reads linked articles"] : []),
  ],
  body: (c) => ({ kind: "chips", items: c.fields.map((field) => field.name) }),
  settings: (c) => [
    { label: "Fields", list: c.fields.map((field) => ({ name: field.name, detail: field.description })) },
    ...(c.instructions.trim() ? [{ label: "Instructions", value: c.instructions.trim() }] : []),
    { label: "Reads linked articles", value: yesNo(c.fetch_external_content) },
    { label: "Model", value: c.engine?.model || "Server default" },
  ],
  result: ExtractResultSchema,
  // What it found for each field, in the step's own field order (the stored
  // result's key order isn't kept); null for a field it didn't find.
  note: (r, c) => {
    const values = fieldValues(r.extracted, c.fields);
    return values.some((field) => field.value !== null) ? { values } : "Found none of its fields";
  },
  // Every field with what it found (or not), how many it found, and whether
  // it read the linked article.
  decisionHeading: "What extract found",
  decision: (r, c) => {
    const values = fieldValues(r.extracted, c.fields);
    const found = values.filter((field) => field.value !== null).length;
    const n = values.length;
    const count = found === n ? `All ${n} fields` : found === 0 ? "None of its fields" : `${found} of ${n} fields`;
    return { facts: [{ label: "Found", value: count }, articleRead(r.enrichment_status)], values };
  },
});
