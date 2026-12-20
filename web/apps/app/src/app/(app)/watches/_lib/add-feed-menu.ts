/** Where the Add a feed menu's search stands: still answering, failed, or
 * answered. */
export const FEED_SEARCH = { LOADING: "loading", OK: "ok", ERROR: "error" } as const;
export type FeedSearchStatus = (typeof FEED_SEARCH)[keyof typeof FEED_SEARCH];

/** In the menu when the search failed, with Retry. */
export const FEEDS_UNREAD = "Couldn't load your feeds.";

/** An answered search, or one still answering: `found` feeds (`left` of them
 * not on the watch yet) and whether the server has `more` past this page. */
export type FeedSearch =
  | { status: typeof FEED_SEARCH.LOADING }
  | { status: typeof FEED_SEARCH.OK; query: string; found: number; left: number; more: boolean };

/** The line the menu shows when it has no feeds to offer, or null when it
 * has some. The search narrows as people type, so the menu never pages: when
 * this page is all on the watch but more exist, it says to type. */
export function feedSearchLine(search: FeedSearch): string | null {
  if (search.status === FEED_SEARCH.LOADING) return "Searching…";
  if (search.left > 0) return null;
  if (search.found === 0) return search.query ? "No feeds match" : "No feeds yet";
  return search.more ? "Type to find more feeds" : "Every feed is already here";
}
