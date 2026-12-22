import { NextResponse, type NextRequest } from "next/server";
import {
  AUTH_COOKIE_NAME,
  SESSION_HINT_COOKIE_NAME,
  getInstanceInfo,
  isHosted,
  loginUrl,
  webRoutes,
  withNext,
} from "@magpie/api-utils";

// Screens a signed-out visitor may open. Matched by whole segment, so
// `/login-help` is not `/login`.
const PUBLIC_ROUTES: readonly string[] = [webRoutes.login, webRoutes.signup, webRoutes.logout];

function isPublic(pathname: string): boolean {
  return PUBLIC_ROUTES.some((route) => pathname === route || pathname.startsWith(`${route}/`));
}

/** The one per-request routing decision.
 *
 * Hosted (the server's `/v1/instance` says so): every page becomes the static
 * self-host page, with the URL kept, since there are no hosted accounts to
 * sign in to. An unreachable API counts as self-hosted.
 *
 * Self-hosted: a cookie-presence gate. A request with neither session cookie
 * goes straight to login (no spinner, no flash), or, on a server with no
 * account yet (`first_account`), to sign-up, since whoever signs up first
 * owns it, and sign-in redirects there too while no account exists. The session hint alone
 * passes: it lives as long as the refresh cookie (which is scoped to the
 * API's session routes, so the app can't see it), and the browser resumes the
 * session from that. Presence only, no validation: a dead cookie
 * still reaches the layout's server-side /me, which owns that verdict. */
export async function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const instance = await getInstanceInfo();
  if (isHosted(instance)) {
    return NextResponse.rewrite(new URL(webRoutes.selfHost, request.url));
  }
  // Only a server that says it has no account sends anyone to sign-up; one
  // that couldn't tell (null) or didn't answer keeps the usual sign-in gate.
  const firstAccount = instance?.first_account === true;
  if (firstAccount && pathname === webRoutes.login) {
    return NextResponse.redirect(new URL(`${webRoutes.signup}${search}`, request.url));
  }
  if (pathname === webRoutes.selfHost || isPublic(pathname)) return NextResponse.next();
  const session = [AUTH_COOKIE_NAME, SESSION_HINT_COOKIE_NAME];
  if (session.some((name) => request.cookies.has(name))) return NextResponse.next();
  const next = `${pathname}${search}`;
  const target = firstAccount ? withNext(webRoutes.signup, next) : loginUrl(next);
  return NextResponse.redirect(new URL(target, request.url));
}

export const config = {
  // Every page: not Next internals, API proxies, or files (a dot in the last segment).
  matcher: ["/((?!_next/|api/|.*\\.[^/]+$).*)"],
};
