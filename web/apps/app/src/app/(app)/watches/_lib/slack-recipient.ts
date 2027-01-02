import { SlackChannelRecipientSchema, SlackUserRecipientSchema, type SlackConfig } from "@magpie/schema";

/** Who a Slack step posts to, as the contract carries it: a channel or a
 * person, by id, with the name the server filled when it was saved. */
export type Recipient = SlackConfig["recipient"];
export type RecipientKind = Recipient["kind"];

/** The kinds of recipient, as the contract names them. */
export const RECIPIENT_KIND = {
  CHANNEL: SlackChannelRecipientSchema.shape.kind.value,
  USER: SlackUserRecipientSchema.shape.kind.value,
} as const;

/** The kinds, in the order Post to lists them. */
export const RECIPIENT_KINDS: readonly RecipientKind[] = [RECIPIENT_KIND.CHANNEL, RECIPIENT_KIND.USER];

/** How each kind of recipient reads: its setting's label, the step by name
 * or, while the name isn't known, by id (as the server's summary says it),
 * one of it, its group in Post to, its way to enter an id there and the
 * id's format (Slack's ids start with these letters), what's said when a
 * list Slack gave whole doesn't hold the pick, and when the list couldn't
 * be read. Typed over the contract's kinds, so a new one fails the type
 * check here. */
export const RECIPIENT_SHOWN: Record<
  RecipientKind,
  {
    label: string;
    named: string;
    unnamed: string;
    one: string;
    group: string;
    enter: string;
    idFormat: string;
    gone: string;
    unread: string;
  }
> = {
  [RECIPIENT_KIND.CHANNEL]: {
    label: "Channel",
    named: "#",
    unnamed: "channel ",
    one: "channel",
    group: "Channels",
    enter: "Enter a channel id",
    idFormat: "Starts with C or G",
    gone: "This channel is gone or the app can't see it. Pick another.",
    unread: "Couldn't load the workspace's channels.",
  },
  [RECIPIENT_KIND.USER]: {
    label: "Person",
    named: "@",
    unnamed: "person ",
    one: "person",
    group: "People",
    enter: "Enter a person's id",
    idFormat: "Starts with U or W",
    gone: "This person is gone from the workspace. Pick another.",
    unread: "Couldn't load the workspace's people.",
  },
};

/** A recipient kind no branch handles: a mistake here, said loudly. */
export function unknownRecipient(kind: never): never {
  throw new Error(`No recipient of kind ${String(kind)}`);
}

/** Where the step posts as a person reads it: `#channel` or `@person`, or its id. */
export function recipientText({ kind, id, name }: Pick<Recipient, "kind" | "id"> & { name?: string }): string {
  const shown = RECIPIENT_SHOWN[kind];
  return name ? `${shown.named}${name}` : `${shown.unnamed}${id}`;
}
