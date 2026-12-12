/** Where the Add a feed menu's search stands: still answering, failed, or
 * answered with `found` feeds (`left` of them not on the watch yet) and
 * whether the server has `more` past this page. */
export type FeedSearch =
  | { status: "loading" }
  | { status: "error" }
  | { status: "ok"; query: string; found: number; left: number; more: boolean };

/** The line the menu shows when it has no feeds to offer, or null when it
 * has some. The search narrows as people type, so the menu never pages: when
 * this page is all on the watch but more exist, it says to type. */
export function feedSearchLine(search: FeedSearch): string | null {
  if (search.status === "loading") return "Searching…";
  if (search.status === "error") return "Couldn't load your feeds";
  if (search.left > 0) return null;
  if (search.found === 0) return search.query ? "No feeds match" : "No feeds yet";
  return search.more ? "Type to find more feeds" : "Every feed is already here";
}
