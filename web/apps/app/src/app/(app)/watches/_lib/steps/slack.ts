import { SlackConfigSchema, SlackResultSchema } from "@magpie/schema";

import { RECIPIENT_SHOWN, recipientText } from "../slack-recipient";

import { cadence, inputSource, isDigest, toResource } from "./delivery";
import { DELIVERED, FAILED, SKIPPED, STOPPED, WAITING, sealed } from "./view";

/** How many fields each card shows, when it shows any. */
function fieldCount(fields: readonly unknown[]): string[] {
  if (fields.length === 0) return [];
  return [fields.length === 1 ? "1 field" : `${fields.length} fields`];
}

/** Slack: posts each post (or a digest) to a Slack channel or person as cards. */
export const SLACK_VIEW = sealed({
  label: "Slack",
  outcomes: [DELIVERED, STOPPED, FAILED, SKIPPED, WAITING],
  config: SlackConfigSchema,
  facts: (c, context) => [
    recipientText(c.recipient),
    toResource(context.resourceName, "a Slack connection"),
    cadence(c),
    ...fieldCount(c.fields ?? []),
  ],
  body: (c) => (c.message ? { kind: "quote", text: c.message } : { kind: "none" }),
  settings: (c, context) => [
    { label: RECIPIENT_SHOWN[c.recipient.kind].label, value: recipientText(c.recipient) },
    { label: "Connection", value: context.resourceName ?? "A Slack connection" },
    ...(c.message ? [{ label: "Message", value: c.message }] : []),
    { label: "Delivery", value: cadence(c) },
    // Each label a card shows, in its order, and the input that fills it.
    {
      label: "Fields",
      list: (c.fields ?? []).map((field) => ({ name: field.label, detail: `From ${inputSource(field.input)}` })),
    },
  ],
  result: SlackResultSchema,
  // A run Slack refused shows its words as the run's error; a delivered one, its status.
  note: (r) => `HTTP ${r.http_status}`,
  decision: () => ({ facts: [] }),
  digest: isDigest,
});
