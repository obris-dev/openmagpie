import { BowerConfigSchema, BowerResultSchema } from "@magpie/schema";

import { cadence, isDigest } from "./delivery";
import { FAILED, SKIPPED, STOPPED, WAITING, done, sealed } from "./view";

/** How many of the signal's columns a push fills. */
function columnCount(columns: Record<string, unknown>): string {
  const n = Object.keys(columns).length;
  return n === 1 ? "1 column" : `${n} columns`;
}

/** OpenBower: sends each post (or a digest) to an OpenBower signal. */
export const BOWER_VIEW = sealed({
  label: "OpenBower",
  outcomes: [done("sent"), STOPPED, FAILED, SKIPPED, WAITING],
  config: BowerConfigSchema,
  facts: (c) => [cadence(c), columnCount(c.columns)],
  body: (c) => ({ kind: "code", text: c.url }),
  settings: (c) => [
    { label: "Target", value: c.url },
    { label: "Delivery", value: cadence(c) },
    { label: "Columns", value: columnCount(c.columns) },
  ],
  result: BowerResultSchema,
  // "HTTP 200 | 1 accepted", or what OpenBower said went wrong.
  note: (r) =>
    [`HTTP ${r.http_status}`, ...(r.accepted != null ? [`${r.accepted} accepted`] : []), ...(r.error ? [r.error] : [])].join(
      " | ",
    ),
  decisionHeading: "The delivery",
  decision: (r, c) => ({
    facts: [
      { label: "Sent to", value: c.url },
      { label: "Result", value: `HTTP ${r.http_status}` },
      ...(r.accepted != null ? [{ label: "Accepted", value: String(r.accepted) }] : []),
      ...(r.error ? [{ label: "OpenBower said", value: [r.error, r.detail].filter(Boolean).join(": ") }] : []),
    ],
  }),
  digest: isDigest,
});
