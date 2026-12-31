import { SlackConfigSchema, SlackResultSchema } from "@magpie/schema";

import { cadence, inputSource, isDigest, toResource } from "./delivery";
import { DELIVERED, FAILED, SKIPPED, STOPPED, WAITING, sealed } from "./view";

/** The channel as a person reads it: `#name`, or `channel <id>` while its
 * name isn't known (as the server's summary says it). */
function channel(c: { channel_id: string; channel_name?: string }): string {
  return c.channel_name ? `#${c.channel_name}` : `channel ${c.channel_id}`;
}

/** How many fields each card shows, when it shows any. */
function fieldCount(fields: readonly unknown[]): string[] {
  if (fields.length === 0) return [];
  return [fields.length === 1 ? "1 field" : `${fields.length} fields`];
}

/** Slack: posts each post (or a digest) to a Slack channel as cards. */
export const SLACK_VIEW = sealed({
  label: "Slack",
  outcomes: [DELIVERED, STOPPED, FAILED, SKIPPED, WAITING],
  config: SlackConfigSchema,
  facts: (c, context) => [
    channel(c),
    toResource(context.resourceName, "a Slack connection"),
    cadence(c),
    ...fieldCount(c.fields ?? []),
  ],
  body: (c) => (c.message ? { kind: "quote", text: c.message } : { kind: "none" }),
  settings: (c, context) => [
    { label: "Channel", value: channel(c) },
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
