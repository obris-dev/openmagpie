import { ExtractConfigSchema, ExtractResultSchema } from "@magpie/schema";

import { FAILED, SKIPPED, STOPPED, WAITING, done, sealed, yesNo } from "./view";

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
    const extracted = r.extracted ?? {};
    const values = c.fields.map((field) => ({ name: field.name, value: extracted[field.name] ?? null }));
    return values.some((field) => field.value !== null) ? { values } : "Found none of its fields";
  },
});
