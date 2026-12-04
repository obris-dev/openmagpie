import { AuthUserSchema, type AuthUser } from "@magpie/schema";

import { RESULT } from "./result";

// Mirrors of the backend's session cookie names (apps/core/auth_api/cookies.py):
// the middleware and the server-side layout read the cookie by name.
export const AUTH_COOKIE_NAME = "auth_token";
// Mirror of SESSION_HINT_COOKIE_NAME (same module): present while a session can
// still be resumed after the access cookie lapses. The refresh cookie itself is
// scoped to the API's auth routes, so the app never sees it.
export const SESSION_HINT_COOKIE_NAME = "auth_session";
// Mirror of LEGACY_REFRESH_COOKIE_NAME: the refresh cookie's old path-`/` name,
// which a browser may still hold until its next refresh clears it.
export const LEGACY_REFRESH_COOKIE_NAME = "refresh_token";

/** "Definitely signed out" (401/403) apart from "we don't know" (network,
 * 5xx, a body off contract), so a blip never bounces a user to login. */
export type MeResult =
  | { status: typeof RESULT.OK; user: AuthUser }
  | { status: typeof RESULT.UNAUTHENTICATED }
  | { status: typeof RESULT.ERROR };

export function classifyMe(res: Response, body: unknown): MeResult {
  if (res.status === 401 || res.status === 403) return { status: RESULT.UNAUTHENTICATED };
  if (!res.ok) return { status: RESULT.ERROR };
  const parsed = AuthUserSchema.safeParse(body);
  return parsed.success ? { status: RESULT.OK, user: parsed.data } : { status: RESULT.ERROR };
}
