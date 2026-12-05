// @magpie/api-utils/server: requests Next's SERVER makes on the user's
// behalf, forwarding the session cookie it received. The server-only guard
// turns any client-side import into a build error, so cookie-forwarding code
// cannot reach the browser bundle.
import "server-only";

import {
  FeedItemListResponseSchema,
  FeedListResponseSchema,
  FeedViewSchema,
  SourceListResponseSchema,
  type FeedItemListResponse,
  type FeedListResponse,
  type FeedView,
  type SourceListResponse,
} from "@magpie/schema";
import type { ZodType } from "zod";

import { SOURCES_PAGE } from "./actions/feeds";
import { GENERIC_FAILURE, UNREACHABLE_FAILURE, fetchJson, refusalOf } from "./request";
import { RESULT } from "./result";
import { apiRoutes, pageAfter } from "./routes";
import { classifyMe, type MeResult } from "./session";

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

/** What a server component can act on: `missing` renders notFound(),
 * `unauthenticated` redirects to login, `error` reaches the error boundary
 * (never an empty state that hides a down backend). An error's message is
 * the client funnel's (request.ts refusalOf). */
export type ServerFetchResult<T> =
  | { status: typeof RESULT.OK; data: T }
  | { status: typeof RESULT.MISSING }
  | { status: typeof RESULT.UNAUTHENTICATED }
  | { status: typeof RESULT.ERROR; message: string };

/** One server-side read, forwarding the session cookie, never cached, and
 * checked against the contract. Only a real 404 is `missing`. */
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
  if (res.status === 401 || res.status === 403) return { status: RESULT.UNAUTHENTICATED };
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
  return fetchParsedWithCookie(apiRoutes.feeds.index, cookieHeader, FeedListResponseSchema);
}

/** One feed's detail for its page header: the config and the source COUNT,
 * not the rows (`?sources=none`; the Sources tab pages them). */
export async function fetchFeedWithCookie(cookieHeader: string, id: string): Promise<ServerFetchResult<FeedView>> {
  return fetchParsedWithCookie(pageAfter(apiRoutes.feeds.detail(id), null, { sources: "none" }), cookieHeader, FeedViewSchema);
}

/** A feed's sources in configured order, a page at a time; `after` continues. */
export async function fetchFeedSourcesWithCookie(
  cookieHeader: string,
  id: string,
  after?: string | null,
): Promise<ServerFetchResult<SourceListResponse>> {
  return fetchParsedWithCookie(
    pageAfter(apiRoutes.feeds.sources(id), after, SOURCES_PAGE),
    cookieHeader,
    SourceListResponseSchema,
  );
}

/** A feed's items, newest first; `after` continues from a `next_cursor`. */
export async function fetchFeedItemsWithCookie(
  cookieHeader: string,
  id: string,
  after?: string | null,
): Promise<ServerFetchResult<FeedItemListResponse>> {
  return fetchParsedWithCookie(pageAfter(apiRoutes.feeds.items(id), after), cookieHeader, FeedItemListResponseSchema);
}
