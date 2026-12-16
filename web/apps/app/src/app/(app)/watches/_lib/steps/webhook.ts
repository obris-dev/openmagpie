import { WebhookConfigSchema, WebhookResultSchema } from "@magpie/schema";

import { AUTH_HEADING, AUTH_LABEL } from "@/app/_lib/webhook-target";

import { cadence, fieldsSetting, isDigest, sends, sentKeys } from "./delivery";
import { FAILED, SKIPPED, STOPPED, WAITING, done, sealed } from "./view";

/** Webhook: sends each post (or a digest of them) to a URL. */
export const WEBHOOK_VIEW = sealed({
  label: "Webhook",
  outcomes: [done("sent"), STOPPED, FAILED, SKIPPED, WAITING],
  config: WebhookConfigSchema,
  facts: (c) => [cadence(c), sends("Sends", sentKeys(c))],
  body: (c) => ({ kind: "code", text: `${c.method} ${c.url}` }),
  settings: (c) => [
    { label: "Target", value: `${c.method} ${c.url}` },
    // None isn't said: a step saved with an Authorization header still sends it.
    ...(c.auth ? [{ label: AUTH_HEADING, value: AUTH_LABEL[c.auth.kind] }] : []),
    { label: "Delivery", value: cadence(c) },
    fieldsSetting("Sends", sentKeys(c)),
  ],
  result: WebhookResultSchema,
  note: (r) => `HTTP ${r.http_status}`,
  // Nothing of its own: where it went, how it was answered and what it sent
  // are the delivery's (the run detail's `delivery`), as for every kind.
  decision: () => ({ facts: [] }),
  digest: isDigest,
});
