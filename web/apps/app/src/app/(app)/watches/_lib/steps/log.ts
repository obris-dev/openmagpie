import { LogConfigSchema, LogResultSchema } from "@magpie/schema";

import { cadence, fieldsSent, isDigest, sends } from "./delivery";
import { FAILED, SKIPPED, STOPPED, WAITING, done, sealed } from "./view";

/** Log: writes each post to the server's log (a delivery with no target). */
export const LOG_VIEW = sealed({
  label: "Log",
  outcomes: [done("logged"), STOPPED, FAILED, SKIPPED, WAITING],
  config: LogConfigSchema,
  facts: (c) => [cadence(c), sends("Logs", c.include_fields)],
  body: (c) => ({ kind: "code", text: c.prefix }),
  settings: (c) => [
    { label: "Prefix", value: c.prefix },
    { label: "Delivery", value: cadence(c) },
    { label: "Logs", value: fieldsSent(c.include_fields) },
  ],
  result: LogResultSchema,
  // A log run has nothing to add to its outcome ("Logged"): no note.
  note: () => "",
  // The line it wrote.
  decisionHeading: "What it logged",
  decision: (r) => ({ facts: r.rendered.trim() ? [{ label: "Wrote", value: r.rendered.trim() }] : [] }),
  digest: isDigest,
});
