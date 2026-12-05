"use client";

import { GENERIC_FAILURE, RESULT, loginUrl, returnPath } from "@magpie/api-utils";
import type { NotifyOptions } from "@magpie/ui";

type Notify = (options: NotifyOptions) => void;

// The client ApiResult's outcomes, as the literal union: a wire model can
// carry its own `status` field, and a bare-string constraint would let one
// through as a guard that compiles and never fires.
type Outcome = { status: typeof RESULT.OK | typeof RESULT.UNAUTHENTICATED | typeof RESULT.ERROR };

/** The outcome gate for a client mutation: an ended session goes to login
 * (and comes back here), a failure toasts, ok proceeds. Use it when a toast
 * is the whole failure response. */
export function ensureOk<R extends Outcome>(
  res: R,
  notify: Notify,
  title: string,
): res is Extract<R, { status: typeof RESULT.OK }> {
  if (res.status === RESULT.UNAUTHENTICATED) {
    window.location.href = loginUrl(returnPath());
    return false;
  }
  if (res.status !== RESULT.OK) {
    notify({ title, body: (res as { message?: string }).message ?? GENERIC_FAILURE, isError: true });
    return false;
  }
  return true;
}

/** The login half of ensureOk alone, for reads whose failure renders inline
 * rather than as a toast. True when the page is leaving for login. */
export function redirectIfUnauthenticated<R extends Outcome>(
  res: R,
): res is Extract<R, { status: typeof RESULT.UNAUTHENTICATED }> {
  if (res.status !== RESULT.UNAUTHENTICATED) return false;
  window.location.href = loginUrl(returnPath());
  return true;
}
