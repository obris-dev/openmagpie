// The one request funnel for cookie-authed API endpoints: network
// failure, session refresh on a 401, the 401 mapping, error-detail
// extraction, and contract validation live here so no fetcher family can
// forget a case.

import type { ZodType } from "zod";

import { RESULT } from "./result";
import { apiRoutes, buildApiFetchUrl } from "./routes";

// Which expected failure an error result is, for callers to branch on.
// `message` is the user-facing copy and never decides behavior.
export const FAILURE = {
  // No response at all: network down, server down, timed out.
  UNREACHABLE: "unreachable",
  // The server answered with an error status.
  REFUSED: "refused",
  // A 404: what was asked for isn't there (deleted, or a wrong link), so
  // asking again won't help.
  MISSING: "missing",
  // A success status whose body is off contract (web and API out of step).
  CONTRACT: "contract",
} as const;
export type Failure = (typeof FAILURE)[keyof typeof FAILURE];

export type ApiResult<T> =
  | { status: typeof RESULT.OK; data: T }
  | { status: typeof RESULT.UNAUTHENTICATED }
  // `httpStatus`: the status the server answered with, when it answered (a
  // caller that knows what a status means where it is can say more than the
  // general line: a 502 from an endpoint that calls another service).
  | { status: typeof RESULT.ERROR; reason: Failure; message: string; code?: string; body?: unknown; httpStatus?: number };

export const GENERIC_FAILURE = "Something went wrong. Please try again.";

// Long enough for a slow-but-working API, short enough that a hang reads as
// unreachable (the retry page) rather than an endless spinner. A caller that
// needs longer passes its own `signal`.
const REQUEST_TIMEOUT_MS = 10_000;

// The transport floor every fetcher family shares: null = the network
// itself failed (server unreachable), everything else answers with the
// response and its best-effort JSON body (null body for 204 and
// non-JSON payloads; empty 401s must not masquerade as network loss).
// Meaning is assigned above this line, by request() or a domain
// classifier, never here. The URL is built outside the try: a missing
// production API URL is a broken build, so it throws instead of reading as
// an unreachable server.
export async function fetchJson(path: string, init?: RequestInit): Promise<{ res: Response; body: unknown } | null> {
  const url = buildApiFetchUrl(path);
  try {
    const res = await fetch(url, init);
    const body = res.status === 204 ? null : await res.json().catch(() => null);
    return { res, body };
  } catch {
    return null;
  }
}

// The {error, detail} envelope's human-readable reason, when present.
export function errorDetail(body: unknown): string {
  return typeof body === "object" && body !== null && "detail" in body
    ? String((body as { detail: unknown }).detail)
    : "";
}

// The envelope's machine-readable code (the domain error enums).
export function errorCode(body: unknown): string {
  return typeof body === "object" && body !== null && "error" in body
    ? String((body as { error: unknown }).error)
    : "";
}

/** What a failure says when the server could not be reached at all. */
export const UNREACHABLE_FAILURE = "Could not reach the server.";

/** The code the API's 404 for a record carries (each app's `<noun>_or_404`):
 * the record isn't there (deleted, or never was). A 404 without it is a route
 * the server doesn't have, such as an older API's. */
export const NOT_FOUND_CODE = "not_found";

/** A refusal's message and code, by the one rule every request follows:
 * only a 400's or 409's detail is user copy (the request was wrong, or
 * lost a race the user should hear about), and only they carry their body
 * (a form's field errors, the watches a delete was refused for); other
 * statuses' bodies are internals, so they read as the general line. A
 * 404's code is kept too, so a record gone reads apart from a missing route. */
export function refusalOf(status: number, body: unknown): { message: string; code?: string; body?: unknown } {
  const classified = status === 400 || status === 409;
  return {
    message: (classified ? errorDetail(body) : "") || GENERIC_FAILURE,
    code: (classified || status === 404 ? errorCode(body) : "") || undefined,
    body: classified ? body : undefined,
  };
}

/** Whether a result says the record it read or wrote is gone (deleted
 * elsewhere, or never was), as the API itself said; an older API's missing
 * route is not, so a newer page against it never reads as "deleted". */
export function isGone(res: ApiResult<unknown>): boolean {
  return res.status === RESULT.ERROR && res.reason === FAILURE.MISSING && res.code === NOT_FOUND_CODE;
}

// schema: the zod validator for the response body, or null for
// no-content endpoints (delete), whose success carries no data.
export async function request<T>(path: string, schema: ZodType<T>, init?: RequestInit): Promise<ApiResult<T>>;
export async function request(path: string, schema: null, init?: RequestInit): Promise<ApiResult<null>>;
export async function request<T>(
  path: string,
  schema: ZodType<T> | null,
  init?: RequestInit,
): Promise<ApiResult<T | null>> {
  const send = () =>
    fetchJson(path, { credentials: "include", signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS), ...init });
  let fetched = await send();
  // A lapsed access token is routine (it lives an hour): resume the session
  // from the refresh cookie and replay the request once, so the caller only
  // hears "unauthenticated" when the session is really over.
  if (fetched?.res.status === 401 && typeof window !== "undefined") {
    const refreshed = await refreshSession();
    if (refreshed === REFRESH.UNREACHABLE) return { status: RESULT.ERROR, reason: FAILURE.UNREACHABLE, message: UNREACHABLE_FAILURE };
    if (refreshed === REFRESH.FAILED) return { status: RESULT.ERROR, reason: FAILURE.REFUSED, message: GENERIC_FAILURE };
    if (refreshed === REFRESH.REFRESHED) fetched = await send();
  }
  if (!fetched) return { status: RESULT.ERROR, reason: FAILURE.UNREACHABLE, message: UNREACHABLE_FAILURE };
  const { res, body } = fetched;
  // 403 lands with 401: a signed-in user is never refused a resource by
  // role, so a 403 means the credential itself no longer qualifies.
  if (res.status === 401 || res.status === 403) return { status: RESULT.UNAUTHENTICATED };
  if (!res.ok) {
    const refusal = refusalOf(res.status, body);
    return {
      status: RESULT.ERROR,
      reason: res.status === 404 ? FAILURE.MISSING : FAILURE.REFUSED,
      httpStatus: res.status,
      ...refusal,
    };
  }
  if (schema === null) return { status: RESULT.OK, data: null };
  const parsed = schema.safeParse(body);
  if (!parsed.success) {
    if (process.env.NODE_ENV !== "production") console.error(`contract mismatch at ${path}:`, parsed.error);
    return { status: RESULT.ERROR, reason: FAILURE.CONTRACT, message: GENERIC_FAILURE };
  }
  return { status: RESULT.OK, data: parsed.data };
}

export const REFRESH = {
  REFRESHED: "refreshed",
  SIGNED_OUT: "signed_out",
  UNREACHABLE: "unreachable",
  // The refresh endpoint answered but failed (5xx, a proxy's 429): the
  // session may be intact, so this is an error, never a sign-out.
  FAILED: "failed",
} as const;
export type RefreshOutcome = (typeof REFRESH)[keyof typeof REFRESH];

// Names the cross-tab lock (Web Locks API) every tab's refresh queues on.
const REFRESH_LOCK = "magpie.session-refresh";
// How long a refresh that lost a rotation race waits for the winner's
// cookies to land before the caller replays its request.
const RACE_SETTLE_MS = 500;

let refreshInFlight: Promise<RefreshOutcome> | null = null;

/** Rotate the session from the refresh cookie, once at a time. Concurrent
 * 401s in this tab share one rotation; other tabs queue on a Web Lock, so a
 * tab never rotates a token another tab just spent (each rotation reads the
 * cookie jar the previous one updated). Where Web Locks are missing (an
 * insecure non-localhost origin), a lost race is the server's 409 (the token
 * is mid-rotation or was rotated moments ago), answered best-effort by
 * giving the winner's cookies a moment to land. Only a 401 from the refresh
 * endpoint means the session is over. */
export function refreshSession(): Promise<RefreshOutcome> {
  refreshInFlight ??= withRefreshLock(rotate).finally(() => {
    refreshInFlight = null;
  });
  return refreshInFlight;
}

async function withRefreshLock(fn: () => Promise<RefreshOutcome>): Promise<RefreshOutcome> {
  const locks = typeof navigator !== "undefined" ? navigator.locks : undefined;
  return locks ? await locks.request(REFRESH_LOCK, fn) : fn();
}

async function rotate(): Promise<RefreshOutcome> {
  // Bounded: this runs while holding the cross-tab lock, so a hang here would
  // stall every tab's refresh.
  const fetched = await fetchJson(apiRoutes.auth.refresh, {
    method: "POST",
    credentials: "include",
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  });
  if (!fetched) return REFRESH.UNREACHABLE;
  if (fetched.res.ok) return REFRESH.REFRESHED;
  if (fetched.res.status === 409) {
    await new Promise((resolve) => setTimeout(resolve, RACE_SETTLE_MS));
    return REFRESH.REFRESHED;
  }
  return fetched.res.status === 401 ? REFRESH.SIGNED_OUT : REFRESH.FAILED;
}

// Verb conveniences over request(): bodies are JSON unless FormData
// (the browser must set the multipart boundary itself).
function bodyInit(method: string, body?: FormData | Record<string, unknown>): RequestInit {
  if (body === undefined) return { method };
  if (body instanceof FormData) return { method, body };
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export const http = {
  /** `signal` aborts a read the caller no longer wants (a tab switched
   * away from before its page came). */
  get<T>(path: string, schema: ZodType<T>, signal?: AbortSignal): Promise<ApiResult<T>> {
    // Joined with the usual timeout, not in place of it.
    const abortable = signal ? { signal: AbortSignal.any([AbortSignal.timeout(REQUEST_TIMEOUT_MS), signal]) } : undefined;
    return request(path, schema, abortable);
  },
  post<T>(path: string, schema: ZodType<T>, body?: FormData | Record<string, unknown>): Promise<ApiResult<T>> {
    return request(path, schema, bodyInit("POST", body));
  },
  put<T>(path: string, schema: ZodType<T>, body: Record<string, unknown>): Promise<ApiResult<T>> {
    return request(path, schema, bodyInit("PUT", body));
  },
  patch<T>(path: string, schema: ZodType<T>, body: Record<string, unknown>): Promise<ApiResult<T>> {
    return request(path, schema, bodyInit("PATCH", body));
  },
  delete(path: string): Promise<ApiResult<null>> {
    return request(path, null, { method: "DELETE" });
  },
  // A body names what to delete when the path cannot (a selection of
  // rows), and such a delete answers a receipt rather than no content.
  deleteWithBody<T>(path: string, schema: ZodType<T>, body: Record<string, unknown>): Promise<ApiResult<T>> {
    return request(path, schema, bodyInit("DELETE", body));
  },
};
