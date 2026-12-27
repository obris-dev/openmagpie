import {
  FeedChangeInputSchema,
  FeedChangeResponseSchema,
  FeedInputSchema,
  FeedItemListResponseSchema,
  FeedListResponseSchema,
  FeedMutationResponseSchema,
  FeedViewSchema,
  SourceCheckResponseSchema,
  SourceInputSchema,
  SourceKindListResponseSchema,
  SourceListResponseSchema,
  SourceRemoveResultSchema,
  SourceSeekResultSchema,
  WatchListResponseSchema,
} from "@magpie/schema";
import type { z } from "zod";

import { http } from "../request";
import { LIST_PAGE, apiRoutes, pageAfter } from "../routes";

/** The feed detail without its source rows, just their count: the shape the
 * feed page's header reads and Pause / Resume answers with. */
export const FEED_LEAN = { sources: "none" };
/** The flag on a feed edit that makes its `sources` replace the feed's set. */
const REPLACE_SOURCES = { replace_sources: "true" };

/** One source as a write sends it (feed create and edit, the batch check):
 * its settings (`spec`, keyed by `kind`), and optional tags and field map.
 * The contract's own input shape (`@magpie/schema`), so it can't drift. */
export type NewSource = z.input<typeof SourceInputSchema>;

/** A feed write (create, edit): name, poll interval, `is_active`, its config
 * `data`, and optionally its whole set of `sources`. The contract's input
 * shape. Edit sends the feed's current `is_active` (an omitted one would
 * resume a paused feed) and its whole `data` (a PUT replaces it). */
export type FeedWrite = z.input<typeof FeedInputSchema>;

/** A change to a feed: pause or resume, and with a resume, `resync_from`.
 * The contract's input shape (`FeedChangeInput`), the one the server
 * validates with and the CLI builds from. */
export type FeedChange = z.input<typeof FeedChangeInputSchema>;

/** A feed resync's options: a preview, a selection, or both. */
export type SeekFeedOptions = { dryRun?: boolean; ids?: string[] };

/** One function per feed endpoint, all on the request funnel (an ApiResult,
 * a refresh on a lapsed session). Lists are keyset pages: pass the previous
 * page's `next_cursor` as `after`. */
export const feedActions = {
  list: (after?: string | null) => http.get(pageAfter(apiRoutes.feeds.index, after, LIST_PAGE), FeedListResponseSchema),
  /** A page of the feeds whose names contain `query`, any case (a picker's
   * search box); every feed when it's empty. */
  search: (query: string, after?: string | null, signal?: AbortSignal) =>
    http.get(
      pageAfter(apiRoutes.feeds.index, after, query ? { ...LIST_PAGE, q: query } : LIST_PAGE),
      FeedListResponseSchema,
      signal,
    ),

  items: (id: string, after?: string | null) =>
    http.get(pageAfter(apiRoutes.feeds.items(id), after, LIST_PAGE), FeedItemListResponseSchema),

  sources: (id: string, after?: string | null) =>
    http.get(pageAfter(apiRoutes.feeds.sources(id), after, LIST_PAGE), SourceListResponseSchema),

  /** The watches that read the feed, newest first. */
  watches: (id: string, after?: string | null) =>
    http.get(pageAfter(apiRoutes.feeds.watches(id), after, LIST_PAGE), WatchListResponseSchema),

  /** The feed's detail, lean (its counts, not its source rows). */
  get: (id: string) => http.get(pageAfter(apiRoutes.feeds.detail(id), null, FEED_LEAN), FeedViewSchema),

  /** Pause or resume. Answers the updated detail, lean (the source count,
   * not the rows), and `resynced_to`. */
  patch: (id: string, change: FeedChange) =>
    http.patch(pageAfter(apiRoutes.feeds.detail(id), null, FEED_LEAN), FeedChangeResponseSchema, change),

  /** Pause (false) or resume (true) polling, a resume from now. */
  setActive: (id: string, active: boolean) => feedActions.patch(id, { is_active: active }),

  /** Resume a paused feed and resync every source from `resyncFrom` (a
   * keyword, a duration or an exact time), in one step. `resynced_to` in the
   * answer is the time they moved to; an older server answers none, having
   * resumed from now. */
  resume: (id: string, resyncFrom: string) => feedActions.patch(id, { is_active: true, resync_from: resyncFrom }),

  /** Create a feed with its starting sources, in one go. */
  create: (feed: FeedWrite) => http.post(apiRoutes.feeds.index, FeedMutationResponseSchema, feed),

  /** Replace a feed's settings and, when `sources` is given, its whole set of
   * sources too (sent with `?replace_sources=true`; without it the server
   * ignores `sources`), in one transaction: a refused source (400 keyed
   * `sources`) saves nothing. Sources kept keep their polling positions; new
   * ones start from now; missing ones are removed. */
  update: (id: string, feed: FeedWrite) =>
    http.put(
      feed.sources ? pageAfter(apiRoutes.feeds.detail(id), null, REPLACE_SOURCES) : apiRoutes.feeds.detail(id),
      FeedMutationResponseSchema,
      feed,
    ),

  /** Delete a feed with its sources and items. Refused (409 `feed_in_use`,
   * the watches in the body) while a watch subscribes to it. */
  remove: (id: string) => http.delete(apiRoutes.feeds.detail(id)),

  /** Every source a feed has, in one read (no paging): what the edit drawer
   * starts from and replaces. */
  allSources: (id: string) => http.get(apiRoutes.feeds.sources(id), SourceListResponseSchema),

  /** The source kinds this server can poll, each ready or naming the setup
   * it still needs (a token, sign-in cookies). */
  sourceKinds: () => http.get(apiRoutes.sourceKinds, SourceKindListResponseSchema),

  /** What saving these sources would do, row by row (new, duplicate,
   * invalid with why). */
  checkSources: (sources: NewSource[]) =>
    http.post(apiRoutes.feedSources.check, SourceCheckResponseSchema, { sources }),

  /** Remove a feed's sources, `{ids}` or every one (`{all: true}`, said
   * outright so an unset selection can never mean "all"), in one transaction.
   * Their polling positions go with them; items stay. */
  removeSources: (id: string, which: { ids: string[] } | { all: true }) =>
    http.deleteWithBody(apiRoutes.feeds.sources(id), SourceRemoveResultSchema, which),

  /** Resync a feed's sources from `to` (a keyword like `now` / `oldest`, a
   * duration like `2h`, or an exact time): all of them, or only `ids`, in one
   * transaction. `dryRun` previews what moves which way. A paused feed
   * resumes and resyncs through `resume`. */
  seekFeed: (id: string, to: string, options: SeekFeedOptions = {}) =>
    http.post(apiRoutes.feeds.sourcesSeek(id), SourceSeekResultSchema, {
      to,
      dry_run: options.dryRun ?? false,
      ...(options.ids ? { ids: options.ids } : {}),
    }),
};
