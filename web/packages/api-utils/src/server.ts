// @magpie/api-utils/server: requests Next's SERVER makes on the user's
// behalf, forwarding the session cookie it received. The server-only guard
// turns any client-side import into a build error, so cookie-forwarding code
// cannot reach the browser bundle.
import "server-only";

import {
  ActivityListResponseSchema,
  ActivitySummarySchema,
  ConnectionListResponseSchema,
  ConnectionStatusListResponseSchema,
  FeedItemListResponseSchema,
  FeedListResponseSchema,
  FeedViewSchema,
  SourceListResponseSchema,
  WatchActionRunListResponseSchema,
  WatchListResponseSchema,
  WatchRunSummarySchema,
  WatchViewSchema,
  WebhookListResponseSchema,
  type ActivityListResponse,
  type ActivitySummary,
  type ConnectionKind,
  type ConnectionListResponse,
  type ConnectionStatusListResponse,
  type FeedItemListResponse,
  type FeedListResponse,
  type FeedView,
  type SourceListResponse,
  type WatchActionRunListResponse,
  type WatchListResponse,
  type WatchRunSummary,
  type WatchView,
  type WebhookListResponse,
} from "@magpie/schema";
import type { ZodType } from "zod";

import { FEED_LEAN } from "./actions/feeds";
import { GENERIC_FAILURE, UNREACHABLE_FAILURE, fetchJson, refusalOf } from "./request";
import { RESULT } from "./result";
import {
  LIST_PAGE,
  ONE_PER_KIND,
  activityParams,
  apiRoutes,
  pageAfter,
  stepRunsParams,
  type ActivityView,
  type RangeView,
} from "./routes";
import { classifyMe, type MeResult } from "./session";
import { SESSION_LAPSED_DIGEST } from "./session-lapse";
import type { ActivityList, StepRunsFilter } from "./types";

// A hung API falls through to the client guard (which retries) instead of
// stalling the page render.
const ME_TIMEOUT_MS = 3_000;
// A page's first read: long enough for a slow-but-working API, short enough
// that a hang reaches the error boundary instead of a stalled navigation.
const PAGE_READ_TIMEOUT_MS = 5_000;

/** The server-side /me, so the signed-in shell renders with the user already
 * resolved. Never cached. A timeout reads as "error", like a network failure. */
export async function fetchMeResultWithCookie(cookieHeader: string): Promise<MeResult> {
  const fetched = await fetchJson(apiRoutes.auth.me, {
    headers: { cookie: cookieHeader },
    cache: "no-store",
    signal: AbortSignal.timeout(ME_TIMEOUT_MS),
  });
  if (!fetched) return { status: RESULT.ERROR };
  return classifyMe(fetched.res, fetched.body);
}

/** What a server component can act on: `missing` renders notFound(), `error`
 * reaches the error boundary (never an empty state that hides a down
 * backend). An error's message is the client funnel's (request.ts refusalOf).
 * A refused session is not a result: it throws SessionLapsedError. */
export type ServerFetchResult<T> =
  | { status: typeof RESULT.OK; data: T }
  | { status: typeof RESULT.MISSING }
  | { status: typeof RESULT.ERROR; message: string };

/** Thrown by a server read the API refused (401/403). The server can't
 * refresh the session (the refresh cookie is scoped to the API's auth
 * routes), so the app's error boundary does it in the browser and retries
 * the render. Thrown rather than returned so no page has to handle it: a
 * click inside the app keeps the layout as it was, so only the page's own
 * read sees the lapse, and every page would otherwise need the same branch. */
export class SessionLapsedError extends Error {
  readonly digest = SESSION_LAPSED_DIGEST;

  constructor() {
    super("The API refused the session cookie.");
    this.name = "SessionLapsedError";
  }
}

/** One server-side read, forwarding the session cookie, never cached, and
 * checked against the contract. Only a real 404 is `missing`; a refused
 * session throws SessionLapsedError. */
export async function fetchParsedWithCookie<T>(
  path: string,
  cookieHeader: string,
  schema: ZodType<T>,
): Promise<ServerFetchResult<T>> {
  const fetched = await fetchJson(path, {
    headers: { cookie: cookieHeader },
    cache: "no-store",
    signal: AbortSignal.timeout(PAGE_READ_TIMEOUT_MS),
  });
  if (!fetched) return { status: RESULT.ERROR, message: UNREACHABLE_FAILURE };
  const { res, body } = fetched;
  if (res.status === 401 || res.status === 403) throw new SessionLapsedError();
  if (res.status === 404) return { status: RESULT.MISSING };
  if (!res.ok) return { status: RESULT.ERROR, message: refusalOf(res.status, body).message };
  const parsed = schema.safeParse(body);
  if (!parsed.success) {
    if (process.env.NODE_ENV !== "production") console.error(`contract mismatch at ${path}:`, parsed.error);
    return { status: RESULT.ERROR, message: GENERIC_FAILURE };
  }
  return { status: RESULT.OK, data: parsed.data };
}

/** The feeds list's first page. */
export async function fetchFeedsPageWithCookie(cookieHeader: string): Promise<ServerFetchResult<FeedListResponse>> {
  return fetchParsedWithCookie(
    pageAfter(apiRoutes.feeds.index, null, LIST_PAGE),
    cookieHeader,
    FeedListResponseSchema,
  );
}

/** The account's connection of `kind`, in a list of at most one (an account
 * has one of each kind): Settings | OpenBower's read. */
export async function fetchConnectionWithCookie(
  cookieHeader: string,
  kind: ConnectionKind,
): Promise<ServerFetchResult<ConnectionListResponse>> {
  return fetchParsedWithCookie(
    pageAfter(apiRoutes.connections.index, null, { ...ONE_PER_KIND, kind }),
    cookieHeader,
    ConnectionListResponseSchema,
  );
}

/** The first page of the account's connections of `kind`, newest first,
 * for a kind it keeps several of (Settings | LLM | Connections). */
export async function fetchConnectionsPageWithCookie(
  cookieHeader: string,
  kind: ConnectionKind,
): Promise<ServerFetchResult<ConnectionListResponse>> {
  return fetchParsedWithCookie(
    pageAfter(apiRoutes.connections.index, null, { ...LIST_PAGE, kind }),
    cookieHeader,
    ConnectionListResponseSchema,
  );
}

/** Each connection of `kind` (one that keeps a report: an LLM's, Slack's) with its
 * status as last checked (no service is called): Settings' LLM and Slack
 * lists' Status column (and Slack's Workspace). */
export async function fetchConnectionStatusesWithCookie(
  cookieHeader: string,
  kind: ConnectionKind,
): Promise<ServerFetchResult<ConnectionStatusListResponse>> {
  return fetchParsedWithCookie(apiRoutes.connections.statuses(kind), cookieHeader, ConnectionStatusListResponseSchema);
}

/** Settings | Webhooks' first page. */
export async function fetchWebhooksPageWithCookie(
  cookieHeader: string,
): Promise<ServerFetchResult<WebhookListResponse>> {
  return fetchParsedWithCookie(
    pageAfter(apiRoutes.webhooks.index, null, LIST_PAGE),
    cookieHeader,
    WebhookListResponseSchema,
  );
}

/** The watches list's first page. */
export async function fetchWatchesPageWithCookie(cookieHeader: string): Promise<ServerFetchResult<WatchListResponse>> {
  return fetchParsedWithCookie(
    pageAfter(apiRoutes.watches.index, null, LIST_PAGE),
    cookieHeader,
    WatchListResponseSchema,
  );
}

/** One watch for its page: its steps in order and the feeds it reads. */
export async function fetchWatchWithCookie(cookieHeader: string, id: string): Promise<ServerFetchResult<WatchView>> {
  return fetchParsedWithCookie(apiRoutes.watches.detail(id), cookieHeader, WatchViewSchema);
}

/** What each of a watch's steps did (runs by state, finished over `range`,
 * none the last 7 days, and the live queue) and how many posts it matched. */
export async function fetchWatchSummaryWithCookie(
  cookieHeader: string,
  id: string,
  range: RangeView = {},
): Promise<ServerFetchResult<WatchRunSummary>> {
  return fetchParsedWithCookie(apiRoutes.watches.summary(id, range), cookieHeader, WatchRunSummarySchema);
}

/** The range's figures across the account's watches (or one), each watch's
 * share and what the account has set up, for the Activity page. */
export async function fetchActivitySummaryWithCookie(
  cookieHeader: string,
  view: ActivityView = {},
): Promise<ServerFetchResult<ActivitySummary>> {
  return fetchParsedWithCookie(apiRoutes.activity.summary(view), cookieHeader, ActivitySummarySchema);
}

/** The first page of one Activity list, for the page. */
export async function fetchActivityPageWithCookie(
  cookieHeader: string,
  list: ActivityList,
  view: ActivityView = {},
): Promise<ServerFetchResult<ActivityListResponse>> {
  return fetchParsedWithCookie(
    pageAfter(apiRoutes.activity.list, null, activityParams(list, view)),
    cookieHeader,
    ActivityListResponseSchema,
  );
}

/** The first page of one step's runs, for its page. */
export async function fetchStepRunsWithCookie(
  cookieHeader: string,
  stepId: string,
  filter?: StepRunsFilter,
): Promise<ServerFetchResult<WatchActionRunListResponse>> {
  return fetchParsedWithCookie(
    pageAfter(apiRoutes.actions.runs(stepId), null, stepRunsParams(filter)),
    cookieHeader,
    WatchActionRunListResponseSchema,
  );
}

/** One feed's detail for its page header: the config and the source COUNT,
 * not the rows (`?sources=none`; the Sources tab pages them). */
export async function fetchFeedWithCookie(cookieHeader: string, id: string): Promise<ServerFetchResult<FeedView>> {
  return fetchParsedWithCookie(pageAfter(apiRoutes.feeds.detail(id), null, FEED_LEAN), cookieHeader, FeedViewSchema);
}

/** A feed's first page of sources, in configured order (the client pages on). */
export async function fetchFeedSourcesWithCookie(
  cookieHeader: string,
  id: string,
): Promise<ServerFetchResult<SourceListResponse>> {
  return fetchParsedWithCookie(
    pageAfter(apiRoutes.feeds.sources(id), null, LIST_PAGE),
    cookieHeader,
    SourceListResponseSchema,
  );
}

/** The first page of a feed's watches, newest first (the client pages on). */
export async function fetchFeedWatchesWithCookie(
  cookieHeader: string,
  id: string,
): Promise<ServerFetchResult<WatchListResponse>> {
  return fetchParsedWithCookie(
    pageAfter(apiRoutes.feeds.watches(id), null, LIST_PAGE),
    cookieHeader,
    WatchListResponseSchema,
  );
}

/** A feed's first page of items, newest published first (the client pages on). */
export async function fetchFeedItemsWithCookie(
  cookieHeader: string,
  id: string,
): Promise<ServerFetchResult<FeedItemListResponse>> {
  return fetchParsedWithCookie(
    pageAfter(apiRoutes.feeds.items(id), null, LIST_PAGE),
    cookieHeader,
    FeedItemListResponseSchema,
  );
}
