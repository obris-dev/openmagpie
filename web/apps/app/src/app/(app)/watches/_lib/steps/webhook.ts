import { WebhookConfigSchema, WebhookResultSchema } from "@magpie/schema";

import { cadence, fieldsSent, isDigest, sends } from "./delivery";
import { FAILED, SKIPPED, STOPPED, WAITING, done, sealed } from "./view";

/** Webhook: sends each post (or a digest of them) to a URL. */
export const WEBHOOK_VIEW = sealed({
  label: "Webhook",
  outcomes: [done("sent"), STOPPED, FAILED, SKIPPED, WAITING],
  config: WebhookConfigSchema,
  facts: (c) => [cadence(c), sends("Sends", c.include_fields)],
  body: (c) => ({ kind: "code", text: `${c.method} ${c.url}` }),
  settings: (c) => [
    { label: "Target", value: `${c.method} ${c.url}` },
    { label: "Delivery", value: cadence(c) },
    { label: "Sends", value: fieldsSent(c.include_fields) },
  ],
  result: WebhookResultSchema,
  note: (r) => `HTTP ${r.http_status}`,
  decisionHeading: "The delivery",
  decision: (r, c) => ({
    facts: [
      { label: "Sent to", value: `${c.method} ${c.url}` },
      { label: "Result", value: `HTTP ${r.http_status}` },
    ],
  }),
  digest: isDigest,
});
