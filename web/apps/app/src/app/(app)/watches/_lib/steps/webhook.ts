import { WebhookConfigSchema, WebhookResultSchema } from "@magpie/schema";

import { AUTH_HEADING, AUTH_LABEL } from "@/app/_lib/webhook-target";

import { cadence, fieldsSetting, isDigest, sends, sentKeys, toResource } from "./delivery";
import { FAILED, SKIPPED, STOPPED, WAITING, done, sealed, type StepContext } from "./view";

/** Where a webhook step sends, as its row and Details say it: its own
 * method and URL, or the saved webhook's name ("To Hiring alerts"). */
function target(
  c: { method: string; url?: string | null; webhook_id?: string | null },
  { resourceName }: StepContext,
): string {
  if (!c.webhook_id) return `${c.method} ${c.url ?? ""}`;
  return toResource(resourceName, "a saved webhook");
}

/** Webhook: sends each post (or a digest of them) to a URL. */
export const WEBHOOK_VIEW = sealed({
  label: "Webhook",
  outcomes: [done("delivered"), STOPPED, FAILED, SKIPPED, WAITING],
  config: WebhookConfigSchema,
  facts: (c, context) => [...(c.webhook_id ? [target(c, context)] : []), cadence(c), sends("Sends", sentKeys(c))],
  // Its own URL as a line of code; a saved webhook's is in Settings.
  body: (c, context) => (c.webhook_id ? { kind: "none" } : { kind: "code", text: target(c, context) }),
  settings: (c, context) => [
    { label: "Target", value: target(c, context) },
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
