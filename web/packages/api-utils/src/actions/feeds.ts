import {
  FeedItemListResponseSchema,
  FeedListResponseSchema,
  FeedMutationResponseSchema,
  FeedViewSchema,
  SourceAddResultSchema,
  SourceCheckResponseSchema,
  SourceListResponseSchema,
  SourceRemoveResultSchema,
  SourceSeekResultSchema,
} from "@magpie/schema";

import { http } from "../request";
import { apiRoutes, pageAfter } from "../routes";

// How many rows a list page shows (feeds, a feed's items, its sources).
export const LIST_PAGE_SIZE = 50;
/** The query every list read sends, the server's first page and the client's
 * next ones alike. (Without a limit the sources endpoint answers every
 * source, which export / set rely on, so the web always asks for a page.) */
export const LIST_PAGE = { limit: String(LIST_PAGE_SIZE) };
/** The feed detail without its source rows, just their count: the shape the
 * feed page's header reads and Pause / Resume answers with. */
export const FEED_LEAN = { sources: "none" };
// A write's preview: the server answers what it would do and changes nothing.
const DRY_RUN = { dry_run: "true" };

/** One source to add: its settings (`spec`, keyed by `kind`) and optional
 * tags. The server checks each on its own. */
export type NewSource = { spec: { kind: string } & Record<string, unknown>; meta?: Record<string, string> };

/** What a feed is, as the create and edit forms send it. Edit sends the
 * feed's current `is_active` (an omitted one would resume a paused feed). */
export type FeedWrite = {
  name: string;
  poll_interval_seconds: number;
  is_active: boolean;
  data: { retention_days: number };
  sources?: NewSource[];
};

/** One function per feed endpoint, all on the request funnel (an ApiResult,
 * a refresh on a lapsed session). Lists are keyset pages: pass the previous
 * page's `next_cursor` as `after`. */
export const feedActions = {
  list: (after?: string | null) => http.get(pageAfter(apiRoutes.feeds.index, after, LIST_PAGE), FeedListResponseSchema),

  items: (id: string, after?: string | null) =>
    http.get(pageAfter(apiRoutes.feeds.items(id), after, LIST_PAGE), FeedItemListResponseSchema),

  sources: (id: string, after?: string | null) =>
    http.get(pageAfter(apiRoutes.feeds.sources(id), after, LIST_PAGE), SourceListResponseSchema),

  /** Pause (false) or resume (true) polling. Answers the updated detail,
   * lean (the source count, not the rows). */
  setActive: (id: string, active: boolean) =>
    http.patch(pageAfter(apiRoutes.feeds.detail(id), null, FEED_LEAN), FeedViewSchema, { is_active: active }),

  /** Create a feed with its starting sources, in one go. */
  create: (feed: FeedWrite) => http.post(apiRoutes.feeds.index, FeedMutationResponseSchema, feed),

  /** Replace a feed's settings (not its sources). */
  update: (id: string, feed: Omit<FeedWrite, "sources">) =>
    http.put(apiRoutes.feeds.detail(id), FeedMutationResponseSchema, feed),

  /** Delete a feed with its sources and items. Refused (409 `feed_in_use`,
   * the watches in the body) while a watch subscribes to it. */
  remove: (id: string) => http.delete(apiRoutes.feeds.detail(id)),

  /** What adding these sources would do, row by row, before any feed exists. */
  checkSources: (sources: NewSource[]) =>
    http.post(apiRoutes.feedSources.check, SourceCheckResponseSchema, { sources }),

  /** Add sources to a feed: new ones are added, ones it has skipped; any
   * invalid row refuses the batch. `dryRun` previews row by row. */
  addSources: (id: string, sources: NewSource[], { dryRun = false } = {}) =>
    http.post(
      pageAfter(apiRoutes.feeds.sources(id), null, dryRun ? DRY_RUN : {}),
      SourceAddResultSchema,
      { sources },
    ),

  /** Remove some of a feed's sources (their polling positions go with them). */
  removeSources: (id: string, ids: string[]) =>
    http.deleteWithBody(apiRoutes.feeds.sources(id), SourceRemoveResultSchema, { ids }),

  /** Move every source's polling position on a feed to `to` (a keyword like
   * `now` / `today` / `oldest`, a duration like `2h`, or an ISO time). */
  seekFeed: (id: string, to: string, { dryRun = false } = {}) =>
    http.post(apiRoutes.feeds.sourcesSeek(id), SourceSeekResultSchema, { to, dry_run: dryRun }),

  /** Move one source's polling position (by the source's own id). */
  seekSource: (sourceId: string, to: string, { dryRun = false } = {}) =>
    http.post(apiRoutes.feedSources.seek(sourceId), SourceSeekResultSchema, { to, dry_run: dryRun }),
};
