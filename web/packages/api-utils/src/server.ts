// @magpie/api-utils/server: requests Next's SERVER makes on the user's
// behalf, forwarding the session cookie it received. The server-only guard
// turns any client-side import into a build error, so cookie-forwarding code
// cannot reach the browser bundle.
import "server-only";

import { fetchJson } from "./request";
import { RESULT } from "./result";
import { apiRoutes } from "./routes";
import { classifyMe, type MeResult } from "./session";

// A hung API falls through to the client guard (which retries) instead of
// stalling the page render.
const ME_TIMEOUT_MS = 3_000;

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
