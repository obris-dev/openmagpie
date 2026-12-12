import { SemanticFilterConfigSchema, SemanticFilterResultSchema } from "@magpie/schema";

import { FAILED, FILTERED_OUT, SKIPPED, WAITING, articleRead, done, sealed, yesNo } from "./view";

/** A filter: judges each post against its criteria; passes go on, the rest
 * stop here. */
export const FILTER_VIEW = sealed({
  label: "Filter",
  outcomes: [done("passed"), FILTERED_OUT, FAILED, SKIPPED, WAITING],
  config: SemanticFilterConfigSchema,
  facts: (c) => [
    `Passes at ${c.threshold.toFixed(2)}`,
    // A default isn't a fact worth a line: only switching it off shows.
    ...(c.fetch_external_content ? [] : ["Skips linked articles"]),
    ...(c.engine?.model ? [`Model ${c.engine.model}`] : []),
  ],
  body: (c) => ({ kind: "quote", text: c.instructions }),
  settings: (c) => [
    { label: "Looks for", value: c.instructions },
    { label: "Passes at", value: c.threshold.toFixed(2) },
    { label: "Reads linked articles", value: yesNo(c.fetch_external_content) },
    { label: "Model", value: c.engine?.model || "Server default" },
  ],
  result: SemanticFilterResultSchema,
  // Its score, then why: "0.91 | Asks for a lighter alternative".
  note: (r) => [r.score.toFixed(2), r.reason.trim()].filter(Boolean).join(" | "),
  // Its score against the bar this run was judged against (stored on the run,
  // so an edit to the step's threshold doesn't rewrite it; an older run, with
  // none stored, shows its score alone), whether it read the linked article,
  // and why.
  decision: (r) => ({
    facts: [
      {
        label: "Confidence",
        value: r.threshold != null ? `${r.score.toFixed(2)} (passes at ${r.threshold.toFixed(2)})` : r.score.toFixed(2),
      },
      ...articleRead(r.enrichment_status),
      // The model that judged it (recorded from now on; older runs have none).
      ...(r.model ? [{ label: "Model", value: r.model }] : []),
    ],
    ...(r.reason.trim() ? { reason: r.reason.trim() } : {}),
  }),
});
