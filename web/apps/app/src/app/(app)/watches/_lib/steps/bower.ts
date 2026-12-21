import { BowerConfigSchema, BowerResultSchema } from "@magpie/schema";
import { formatCount } from "@magpie/ui";

import { cadence, inputSource, isDigest, toResource } from "./delivery";
import { FAILED, SKIPPED, STOPPED, WAITING, done, sealed, type StepContext } from "./view";

/** Where it sends: a saved signal by name, or its own webhook URL. */
function target(c: { url?: string | null; signal_id?: string | null }, { resourceName }: StepContext): string {
  if (!c.signal_id) return c.url ?? "";
  return toResource(resourceName, "a saved signal");
}

/** How many of the signal's columns a push fills. */
function columnCount(columns: Record<string, unknown>): string {
  const n = Object.keys(columns).length;
  return n === 1 ? "1 column" : `${n} columns`;
}

/** OpenBower: sends each post (or a digest) to an OpenBower signal. */
export const BOWER_VIEW = sealed({
  label: "OpenBower",
  outcomes: [done("delivered"), STOPPED, FAILED, SKIPPED, WAITING],
  config: BowerConfigSchema,
  facts: (c, context) => [...(c.signal_id ? [target(c, context)] : []), cadence(c), columnCount(c.columns)],
  // Its own URL as a line of code; a saved signal's is in Settings.
  body: (c, context) => (c.signal_id ? { kind: "none" } : { kind: "code", text: target(c, context) }),
  settings: (c, context) => [
    { label: "Target", value: target(c, context) },
    { label: "Delivery", value: cadence(c) },
    // Each of the signal's columns and the input that fills it.
    {
      label: "Columns",
      list: Object.entries(c.columns).map(([column, ref]) => ({ name: column, detail: `From ${inputSource(ref)}` })),
    },
  ],
  result: BowerResultSchema,
  // "HTTP 200 | 1 accepted", or what OpenBower said went wrong.
  note: (r) =>
    [`HTTP ${r.http_status}`, ...(r.accepted != null ? [`${formatCount(r.accepted)} accepted`] : []), ...(r.error ? [r.error] : [])].join(
      " | ",
    ),
  // What OpenBower said. Where it went, how it was answered and what it sent
  // are the delivery's (the run detail's `delivery`), as for every kind.
  decision: (r) => ({
    facts: [
      ...(r.accepted != null ? [{ label: "Accepted", value: formatCount(r.accepted) }] : []),
      ...(r.error ? [{ label: "OpenBower said", value: [r.error, r.detail].filter(Boolean).join(": ") }] : []),
    ],
  }),
  digest: isDigest,
});
