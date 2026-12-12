import { fieldErrors } from "@magpie/api-utils";

/** How many feeds a watch reads: the server's `WATCH_MAX_FEEDS` (the
 * contract's `WatchChangeInput.feed_ids` max, which a test holds this to). */
export const WATCH_MAX_FEEDS = 100;

/** The feed set with `id` added (once: a feed picked twice is there once). */
export function withFeed(ids: readonly string[], id: string): string[] {
  return ids.includes(id) ? [...ids] : [...ids, id];
}

export function withoutFeed(ids: readonly string[], id: string): string[] {
  return ids.filter((other) => other !== id);
}

/** What a refused feed change says: the server's own words under its field
 * (a feed gone, past the cap), which carry no `detail`, else `fallback`. */
export function refusalLine(body: unknown, fallback: string): string {
  return Object.values(fieldErrors(body))[0] ?? fallback;
}
