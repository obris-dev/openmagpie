import type { WatchActionRunListResponse } from "@magpie/schema";

import type { Noun } from "../../_components/list-footer";
import type { RunWire } from "./steps";

type RunPost = NonNullable<WatchActionRunListResponse["feed_items"]>[string];

/** A run with the post it judged and that post's feed, joined from the
 * page's side tables (a pruned post is absent). */
export type RunRow = { run: RunWire; post: RunPost | undefined; feedName: string | undefined };

/** Join a page's runs to its side tables as the page arrives, so paging
 * keeps them (the list holds rows, not the response). */
export function rowsOf(page: WatchActionRunListResponse): { items: RunRow[]; next_cursor?: string | null } {
  const posts = page.feed_items ?? {};
  const feeds = page.feeds ?? {};
  return {
    items: (page.items ?? []).map((run) => {
      const post = posts[run.feed_item_id];
      return { run, post, feedName: post ? feeds[post.feed_id]?.name : undefined };
    }),
    next_cursor: page.next_cursor,
  };
}

/** A run's headline: its post's title. A pruned post is absent from the side
 * table; a stored one may have no title (a comment or a tweet). Two
 * different empty states. */
export function runTitle({ post }: RunRow): string {
  return post === undefined ? "Post no longer stored" : post.title.trim() || "Untitled post";
}

/** What a list of runs counts, for its footer and empty line. */
export const RUN_NOUN: Noun = { one: "run", many: "runs" };

/** A run's time as a row names it: an exact moment (`moment`), or how long
 * ago for a run still waiting. */
export type RunTime = { moment: boolean; label: "Processed" | "Queued" | "Entered"; iso: string };

/** A run's one time, named: when it was processed once it's done, when it
 * was queued while it waits. The row and the drawer both say it this way,
 * so it's never mistaken for the post's own time (when it was published). */
export function runTime(run: RunWire): RunTime | null {
  if (run.completed_at) return { moment: true, label: "Processed", iso: run.completed_at };
  return run.created_at ? { moment: false, label: "Queued", iso: run.created_at } : null;
}

/** When a run's post came into its watch (the run was queued), as a moment:
 * the time Activity's Entered list orders and ranges its rows by. */
export function entryTime(run: RunWire): RunTime | null {
  return run.created_at ? { moment: true, label: "Entered", iso: run.created_at } : null;
}
