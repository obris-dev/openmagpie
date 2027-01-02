import { SlackChannelRecipientSchema, SlackFieldSchema, SlackUserRecipientSchema, type SlackConfig } from "@magpie/schema";

import { newCheck } from "@/app/_lib/form-check";
import type { Recipient, RecipientKind } from "../slack-recipient";
import {
  DELIVERY_FIELD,
  ROW_SHAPE,
  checkDelivery,
  deliveryConfig,
  deliveryOf,
  startDelivery,
  unreadableDelivery,
  type DeliveryValues,
  type InputRowsSpec,
} from "./delivery";
import type { StepConfig, StepForm } from "./view";

/** A Slack step's settings as the form sends them, keyed as the contract
 * names them: the lines each card shows and when it posts
 * (`DELIVERY_FIELD`), the connection it posts through, who to, and the
 * message above the cards. */
export const SLACK_FIELD = {
  ...DELIVERY_FIELD,
  CONNECTION_ID: "connection_id",
  RECIPIENT: "recipient",
  MESSAGE: "message",
} as const;

/** The contract's bounds on a Slack step (a test holds them to it): the
 * lines a card shows, and its message (its box takes no more). */
export const SLACK_FIELDS_MAX = 10;
export const SLACK_MESSAGE_MAX = 300;

/** What the list of a card's lines is headed. */
export const SLACK_LIST_HEADING = "What each card shows";

/** What Post to, the setting of who the step posts to, is labelled. */
export const SLACK_POST_TO = "Post to";

/** What a card with no lines shows. */
export const SLACK_NO_LINES = "Only the linked title";

/** A card's lines: a list, each labelled as typed. */
export const SLACK_ROWS: InputRowsSpec = {
  field: SLACK_FIELD.FIELDS,
  heading: SLACK_LIST_HEADING,
  shape: ROW_SHAPE.LIST,
  entry: SlackFieldSchema,
  max: SLACK_FIELDS_MAX,
  empty: SLACK_NO_LINES,
  words: { one: "line", many: "lines", second: "Label" },
};

/** Who the step posts to as the form holds it: the kind and id it saves, and
 * the name it's shown by (the saved one, or the listed one just picked; ""
 * for an id typed in), which the server replaces with Slack's. */
export type RecipientPick = { kind: RecipientKind; id: string; name: string };

/** A Slack step's form: its lines and cadence, its connection, who to (null
 * until picked) and its message. */
export type SlackValues = DeliveryValues & {
  connectionId: string | null;
  recipient: RecipientPick | null;
  message: string;
};

/** A saved recipient the contract can read, or null. */
function savedRecipient(saved: unknown): Recipient | null {
  const channel = SlackChannelRecipientSchema.safeParse(saved);
  if (channel.success) return channel.data;
  const user = SlackUserRecipientSchema.safeParse(saved);
  return user.success ? user.data : null;
}

export const SLACK_FORM: StepForm<SlackValues, SlackConfig> = {
  fields: Object.values(SLACK_FIELD),
  fieldOf: {
    rows: SLACK_FIELD.FIELDS,
    delivery: SLACK_FIELD.DELIVERY,
    every: SLACK_FIELD.EVERY,
    connectionId: SLACK_FIELD.CONNECTION_ID,
    recipient: SLACK_FIELD.RECIPIENT,
    message: SLACK_FIELD.MESSAGE,
  },
  // No lines to start: the linked title is on every card already.
  empty: () => ({ ...startDelivery(), rows: [], connectionId: null, recipient: null, message: "" }),
  fromConfig: (config) => {
    const recipient = savedRecipient(config[SLACK_FIELD.RECIPIENT]);
    const connectionId = config[SLACK_FIELD.CONNECTION_ID];
    const message = config[SLACK_FIELD.MESSAGE];
    return {
      ...deliveryOf(config, SLACK_ROWS),
      connectionId: typeof connectionId === "string" && connectionId ? connectionId : null,
      recipient: recipient && { kind: recipient.kind, id: recipient.id, name: recipient.name ?? "" },
      message: typeof message === "string" ? message : "",
    };
  },
  // The recipient as the contract's, no other key: its kind, id and the name
  // it's shown by, which the server replaces with Slack's.
  toConfig: (values, prior: StepConfig = {}) => {
    const { connectionId, recipient } = values;
    // The check requires both, and a form is only saved once it passes.
    if (!connectionId || !recipient) throw new Error("A Slack step is saved with its connection and recipient picked.");
    return {
      ...prior,
      ...deliveryConfig(values, SLACK_ROWS),
      [SLACK_FIELD.CONNECTION_ID]: connectionId,
      [SLACK_FIELD.RECIPIENT]: { kind: recipient.kind, id: recipient.id, name: recipient.name },
      [SLACK_FIELD.MESSAGE]: values.message.trim(),
    };
  },
  unreadable: (config) => {
    const unreadable = unreadableDelivery(config, SLACK_ROWS);
    const saved = config[SLACK_FIELD.RECIPIENT];
    if (saved !== undefined && !savedRecipient(saved)) unreadable.push(SLACK_POST_TO);
    return unreadable;
  },
  changed: () => [],
  check: (values) => {
    const check = newCheck();
    if (!values.connectionId) check.required.push(SLACK_FIELD.CONNECTION_ID);
    if (!values.recipient?.id.trim()) check.required.push(SLACK_FIELD.RECIPIENT);
    if (values.rows.length > SLACK_FIELDS_MAX) {
      check.problems[SLACK_FIELD.FIELDS] = `A card shows at most ${SLACK_FIELDS_MAX} lines.`;
    }
    checkDelivery(values, SLACK_ROWS, check);
    return check;
  },
};
