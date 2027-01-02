import { isGone, type ApiResult } from "@magpie/api-utils";
import type { SlackChannel, SlackUser } from "@magpie/schema";
import { formatCount, searchGroups, type SearchGroup } from "@magpie/ui";

import { RECIPIENT_KIND, RECIPIENT_KINDS, RECIPIENT_SHOWN, unknownRecipient, type RecipientKind } from "../slack-recipient";
import { READ, type Read } from "../use-read";
import type { RecipientPick } from "./slack";

/** Why a Post to list couldn't be read: Slack won't take the connection's
 * token, or it lacks a scope (`message`, the server's words; entering it
 * again in Settings fixes it, Retry doesn't), too many reads just now (wait
 * a minute), the connection is gone (its field says so), or anything else
 * (Retry). */
export const LIST_FAILURE = { RECONNECT: "reconnect", BUSY: "busy", GONE: "gone", FAILED: "failed" } as const;
export type ListFailure =
  | { why: typeof LIST_FAILURE.RECONNECT; message: string }
  | { why: typeof LIST_FAILURE.BUSY }
  | { why: typeof LIST_FAILURE.GONE }
  | { why: typeof LIST_FAILURE.FAILED };

/** What a busy list says: the server's throttle, or Slack asking it to slow down. */
export const LIST_BUSY = "Too many reads just now. Try again in a minute.";

/** A Post to list read: its items, and whether Slack gave all of it. */
export type ListRead<T> = Read<{ items: T[]; complete: boolean }, ListFailure>;

/** The failure a list read's refusal comes to, by the status the server
 * answered: the coded 409 (the connection needs its token again), a 429
 * (the server's throttle) or 503 (Slack's), the connection gone (its coded
 * 404), anything else. */
export function listFailureOf(res: Extract<ApiResult<unknown>, { status: "error" }>): ListFailure {
  if (isGone(res)) return { why: LIST_FAILURE.GONE };
  switch (res.httpStatus) {
    case 409:
      return { why: LIST_FAILURE.RECONNECT, message: res.message };
    case 429:
    case 503:
      return { why: LIST_FAILURE.BUSY };
    default:
      return { why: LIST_FAILURE.FAILED };
  }
}

/** What each kind's list holds. */
export type Listed = { [RECIPIENT_KIND.CHANNEL]: SlackChannel; [RECIPIENT_KIND.USER]: SlackUser };

/** Post to's lists, one per kind. */
export type PostToLists = { [K in RecipientKind]: ListRead<Listed[K]> };

/** What a choice in Post to is: a listed channel or person, "Enter an id"
 * (its list stopped short or couldn't be read), or the line saying more are
 * there to be found by typing. */
export const POST_TO_OPTION = { PICK: "pick", ENTER: "enter", MORE: "more" } as const;

/** One choice in Post to. */
export type PostToOption = {
  key: string;
  kind: RecipientKind;
  group: string;
  role: (typeof POST_TO_OPTION)[keyof typeof POST_TO_OPTION];
  /** Null unless a listed one (`PICK`). */
  pick: RecipientPick | null;
  label: string;
  aside: string | null;
  /** What a search finds it by, past its label and aside. */
  also: string[];
};

/** How many of a group Post to shows at once; the rest are found by typing. */
export const POST_TO_SHOWN = 100;

function channelOption(one: SlackChannel): PostToOption {
  const kind = RECIPIENT_KIND.CHANNEL;
  return {
    key: `${kind}:${one.id}`,
    kind,
    group: RECIPIENT_SHOWN[kind].group,
    role: POST_TO_OPTION.PICK,
    pick: { kind, id: one.id, name: one.name },
    label: `${RECIPIENT_SHOWN[kind].named}${one.name}`,
    aside: one.is_private ? "Private" : null,
    also: [],
  };
}

function userOption(one: SlackUser): PostToOption {
  const kind = RECIPIENT_KIND.USER;
  return {
    key: `${kind}:${one.id}`,
    kind,
    group: RECIPIENT_SHOWN[kind].group,
    role: POST_TO_OPTION.PICK,
    pick: { kind, id: one.id, name: one.name },
    label: one.name,
    aside: one.handle ? `${RECIPIENT_SHOWN[kind].named}${one.handle}` : null,
    also: one.real_name ? [one.real_name] : [],
  };
}

/** A kind's group of listed choices, empty until its list is read. */
function listedGroup(kind: RecipientKind, lists: PostToLists): SearchGroup<PostToOption> {
  const heading = RECIPIENT_SHOWN[kind].group;
  switch (kind) {
    case RECIPIENT_KIND.CHANNEL: {
      const read = lists[kind];
      return { heading, items: read.status === READ.OK ? read.data.items.map(channelOption) : [] };
    }
    case RECIPIENT_KIND.USER: {
      const read = lists[kind];
      return { heading, items: read.status === READ.OK ? read.data.items.map(userOption) : [] };
    }
    default:
      return unknownRecipient(kind);
  }
}

/** Whether a kind's group ends with "Enter an id": its list stopped short,
 * or couldn't be read. */
function offersEntry(read: ListRead<unknown>): boolean {
  return (read.status === READ.OK && !read.data.complete) || read.status === READ.ERROR;
}

function special(kind: RecipientKind, role: PostToOption["role"], label: string): PostToOption {
  return { key: `${kind}:${role}`, kind, group: RECIPIENT_SHOWN[kind].group, role, pick: null, label, aside: null, also: [] };
}

/** Post to's choices for `query`, by the one rule for grouped pickers
 * (`searchGroups`: words matching a heading keep its group): the channels
 * (`#name`, Private aside), then the people (their name, their handle
 * aside; found by name, full name or handle). Each group shows at most
 * `POST_TO_SHOWN`, then says how many more typing finds, and ends with its
 * way to enter an id when it offers one (`offersEntry`). */
export function postToOptions(lists: PostToLists, query: string): PostToOption[] {
  const groups = RECIPIENT_KINDS.map((kind) => listedGroup(kind, lists));
  const found = searchGroups(groups, query, (option) => [option.label, option.aside ?? "", ...option.also].join(" "));
  return RECIPIENT_KINDS.flatMap((kind) => {
    const items = found.find((group) => group.heading === RECIPIENT_SHOWN[kind].group)?.items ?? [];
    const rest = items.length - POST_TO_SHOWN;
    return [
      ...items.slice(0, POST_TO_SHOWN),
      ...(rest > 0 ? [special(kind, POST_TO_OPTION.MORE, `Type to find the other ${formatCount(rest)}`)] : []),
      ...(offersEntry(lists[kind]) ? [special(kind, POST_TO_OPTION.ENTER, RECIPIENT_SHOWN[kind].enter)] : []),
    ];
  });
}

/** What's to know of `pick` in its list: that it's gone from a list Slack
 * gave whole, or what `of` says of the listed one; null while the list
 * isn't read, or stopped short of it. */
function listedNote<T extends { id: string }>(
  pick: RecipientPick,
  read: ListRead<T>,
  of: (found: T) => string | null,
): string | null {
  if (read.status !== READ.OK) return null;
  const found = read.data.items.find((one) => one.id === pick.id);
  if (found) return of(found);
  return read.data.complete ? RECIPIENT_SHOWN[pick.kind].gone : null;
}

/** What Post to says under it about the pick, or null: that it's gone from a
 * list Slack gave whole (another is to be picked), or, for a public channel
 * the app isn't in, that the app is to be invited first (`bot`, the name it
 * goes by, when read). */
export function pickedNote(pick: RecipientPick | null, lists: PostToLists, bot: string | null): string | null {
  if (!pick) return null;
  switch (pick.kind) {
    case RECIPIENT_KIND.CHANNEL:
      return listedNote(pick, lists[pick.kind], (channel) =>
        channel.is_member ? null : bot ? `Invite the app to it first: /invite @${bot}` : "Invite the app to it in Slack first.",
      );
    case RECIPIENT_KIND.USER:
      return listedNote(pick, lists[pick.kind], () => null);
    default:
      return unknownRecipient(pick.kind);
  }
}

/** Whether `pick` is an id entered by hand, as far as its list can say: its
 * list couldn't be read, or stopped short of it. Its box then shows it. */
export function enteredPick(pick: RecipientPick | null, lists: PostToLists): boolean {
  if (!pick) return false;
  const read: ListRead<{ id: string }> = lists[pick.kind];
  if (read.status === READ.ERROR) return true;
  return read.status === READ.OK && !read.data.complete && !read.data.items.some((one) => one.id === pick.id);
}
