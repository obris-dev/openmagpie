import {
  type SlackConfig,
  SlackChannelRecipientSchema,
  SlackConfigSchema,
  SlackResultSchema,
  SlackUserRecipientSchema,
} from "@magpie/schema";

import { cadence, inputSource, isDigest, toResource } from "./delivery";
import { DELIVERED, FAILED, SKIPPED, STOPPED, WAITING, sealed } from "./view";

type Recipient = SlackConfig["recipient"];

/** The kinds of recipient, as the contract names them. */
const RECIPIENT_KIND = {
  CHANNEL: SlackChannelRecipientSchema.shape.kind.value,
  USER: SlackUserRecipientSchema.shape.kind.value,
} as const;

/** How each kind of recipient reads: its setting's label, and the step
 * by name or, while the name isn't known, by id (as the server's summary
 * says it); typed over the contract's kinds, so a new one fails the type
 * check here. */
const RECIPIENT_SHOWN: Record<Recipient["kind"], { label: string; named: string; unnamed: string }> = {
  [RECIPIENT_KIND.CHANNEL]: { label: "Channel", named: "#", unnamed: "channel " },
  [RECIPIENT_KIND.USER]: { label: "Person", named: "@", unnamed: "person " },
};

/** Where the step posts as a person reads it: `#channel` or `@person`, or its id. */
function recipient({ kind, id, name }: Recipient): string {
  const shown = RECIPIENT_SHOWN[kind];
  return name ? `${shown.named}${name}` : `${shown.unnamed}${id}`;
}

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
    recipient(c.recipient),
    toResource(context.resourceName, "a Slack connection"),
    cadence(c),
    ...fieldCount(c.fields ?? []),
  ],
  body: (c) => (c.message ? { kind: "quote", text: c.message } : { kind: "none" }),
  settings: (c, context) => [
    { label: RECIPIENT_SHOWN[c.recipient.kind].label, value: recipient(c.recipient) },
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
