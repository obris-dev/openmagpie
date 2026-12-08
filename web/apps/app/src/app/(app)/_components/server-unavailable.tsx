"use client";

import { useEffect, useEffectEvent, useRef, useState, useSyncExternalStore } from "react";
import { CloudIcon, ExclamationTriangleIcon } from "@heroicons/react/24/outline";
import { Button } from "@magpie/ui";
import { FAILURE, RESULT, authActions, type Failure } from "@magpie/api-utils";

/** The full-page state for /me failing for a non-auth reason: the server
 * unreachable, or reachable but failing (an error status, a body off
 * contract). Icon, a headline naming which, and AUTO-retry on a backoff
 * (blips self-heal; the button is the manual override). A probe repeats the
 * check that failed (/me, refreshing on a lapsed access token) and reloads
 * only once it answers for real (the user, or the session is over), and one
 * reload then routes through the guard (signed in -> shell, session gone ->
 * login); a failing server keeps backing off instead of reloading.
 * Deliberately not a redirect: a blip must never bounce a signed-in user to
 * login. Deliberately NOT PageState: this is a page-level alert with live
 * retry status, not a card inside a layout. */

const RETRY_DELAYS_SECONDS = [2, 4, 8, 15, 30] as const;
const MAX_DELAY_SECONDS = RETRY_DELAYS_SECONDS[RETRY_DELAYS_SECONDS.length - 1] ?? 30;
// A hung API must count as a failed probe (and back off), not a probe that never ends.
const PROBE_TIMEOUT_MS = 5_000;

const HEADLINE: Record<Failure, string> = {
  [FAILURE.UNREACHABLE]: "Can't reach the server",
  [FAILURE.REFUSED]: "The server ran into a problem",
  [FAILURE.MISSING]: "The server ran into a problem",
  [FAILURE.CONTRACT]: "The server ran into a problem",
};

// Reactive navigator.onLine: the one cause we can actually DETECT, so it
// is the only one we name. Server snapshot says online (the state only
// matters client-side).
function subscribeOnline(onChange: () => void) {
  window.addEventListener("online", onChange);
  window.addEventListener("offline", onChange);
  return () => {
    window.removeEventListener("online", onChange);
    window.removeEventListener("offline", onChange);
  };
}
function useIsOnline(): boolean {
  return useSyncExternalStore(
    subscribeOnline,
    () => window.navigator.onLine,
    () => true,
  );
}

export function ServerUnavailable({ reason }: { reason: Failure }) {
  const [secondsLeft, setSecondsLeft] = useState<number>(RETRY_DELAYS_SECONDS[0]);
  const [probing, setProbing] = useState(false);
  const attempt = useRef(0);
  const online = useIsOnline();
  const unreachable = reason === FAILURE.UNREACHABLE;

  async function probe() {
    setProbing(true);
    // The same check that failed, refresh included: a probe of /me alone
    // would read a lapsed access cookie's 401 as "answered" and reload into
    // the same failing refresh, every few seconds, forever.
    const result = await authActions.me({ cache: "no-store", signal: AbortSignal.timeout(PROBE_TIMEOUT_MS) });
    if (result.status !== RESULT.ERROR) {
      window.location.reload();
      return;
    }
    attempt.current += 1;
    setSecondsLeft(RETRY_DELAYS_SECONDS[attempt.current] ?? MAX_DELAY_SECONDS);
    setProbing(false);
  }

  const probeNow = useEffectEvent(() => {
    if (!probing) void probe();
  });

  // One tick per second; the last tick probes. Both run in the timer
  // callback, never in an updater or synchronously in the effect.
  useEffect(() => {
    if (probing) return;
    const timer = setTimeout(() => {
      if (secondsLeft <= 1) probeNow();
      else setSecondsLeft(secondsLeft - 1);
    }, 1000);
    return () => clearTimeout(timer);
  }, [secondsLeft, probing]);

  // Connectivity returning is the strongest signal there is: probe at once
  // (after a failed attempt) instead of waiting out the countdown.
  useEffect(() => {
    const onOnline = () => {
      if (attempt.current > 0) probeNow();
    };
    window.addEventListener("online", onOnline);
    return () => window.removeEventListener("online", onOnline);
  }, []);

  const Icon = unreachable ? CloudIcon : ExclamationTriangleIcon;
  return (
    <main className="grid min-h-dvh place-items-center bg-canvas p-6">
      <div className="w-full max-w-sm rounded-sm border border-hairline bg-surface p-8 text-center">
        <Icon aria-hidden className="mx-auto h-10 w-10 text-faint" />
        <h1 role="alert" className="mt-4 text-lg font-semibold text-foreground">
          {HEADLINE[reason]}
        </h1>
        {unreachable && !online && (
          <p className="mt-2 text-sm text-muted">
            You&apos;re offline. We&apos;ll retry when your connection returns.
          </p>
        )}
        {/* Announced on state changes only; the per-second count is hidden from assistive tech. */}
        <p role="status" className="mt-3 text-xs text-faint">
          {probing ? "Retrying…" : ""}
        </p>
        {!probing && (
          <p aria-hidden className="text-xs text-faint">
            Retrying in {secondsLeft}s
          </p>
        )}
        <Button onClick={() => void probe()} loading={probing} fullWidth className="mt-5">
          Retry now
        </Button>
      </div>
    </main>
  );
}
