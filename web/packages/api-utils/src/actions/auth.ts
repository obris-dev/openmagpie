import { AuthUserSchema } from "@magpie/schema";

import { apiFetch, apiFetchParsed } from "../fetch-wrapper";
import { fetchJson, http, request } from "../request";
import { apiRoutes } from "../routes";
import { BrowserAuthResponseSchema, DeviceSessionInfoSchema } from "../types";
import type { AuthLoginBody, AuthSignupBody } from "../types";

/**
 * One function per auth endpoint. Each one owns its route, method, and
 * response schema so call sites just say "what they want" without
 * threading routes / schemas / methods through their imports.
 *
 * `me` rides the request funnel (refresh on a lapsed access token, an
 * ApiResult instead of a throw). The rest still use the legacy fetch
 * wrapper until the auth forms move over: read responses
 * (`deviceSessionInfo`) are runtime-validated via Zod, so a malformed body
 * throws instead of silently flowing into the auth store. Write endpoints with no body of interest (`deny`,
 * `complete`) skip parsing since callers only care about success/error.
 */
// A logout that hangs this long is treated as failed, so the user gets the
// retry instead of a spinner.
const LOGOUT_TIMEOUT_MS = 10_000;

export const authActions = {
  // `init` lets a caller bound or uncache the check (the retry page's probe).
  me: (init?: RequestInit) =>
    init ? request(apiRoutes.auth.me, AuthUserSchema, init) : http.get(apiRoutes.auth.me, AuthUserSchema),

  /** End the session on the server. True once the server confirmed it (its
   * response also clears the session cookies); false when it couldn't be
   * reached or refused, since the session is then still live. Not on the
   * funnel: a logout never wants a refresh first, and a 403 here is a refusal,
   * not a signed-out user. */
  logout: async (): Promise<boolean> => {
    const fetched = await fetchJson(apiRoutes.auth.logout, {
      method: "POST",
      credentials: "include",
      signal: AbortSignal.timeout(LOGOUT_TIMEOUT_MS),
    });
    return fetched?.res.ok ?? false;
  },

  signup: (body: AuthSignupBody) =>
    apiFetchParsed(BrowserAuthResponseSchema, apiRoutes.auth.signup, {
      method: "POST",
      body,
    }),

  login: (body: AuthLoginBody) =>
    apiFetchParsed(BrowserAuthResponseSchema, apiRoutes.auth.login, {
      method: "POST",
      body,
    }),

  deviceSessionInfo: (sessionId: string) =>
    apiFetchParsed(
      DeviceSessionInfoSchema,
      apiRoutes.auth.deviceSessionInfo(sessionId),
    ),

  deviceSessionComplete: (sessionId: string, userCode: string) =>
    apiFetch(apiRoutes.auth.deviceSessionComplete(sessionId), {
      method: "POST",
      body: { user_code: userCode },
    }),

  deviceSessionDeny: (sessionId: string) =>
    apiFetch(apiRoutes.auth.deviceSessionDeny(sessionId), {
      method: "POST",
    }),
};
