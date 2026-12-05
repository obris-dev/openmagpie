"use client";

import { useEffect, useRef, useState } from "react";
import { ExclamationTriangleIcon } from "@heroicons/react/24/outline";
import { RESULT, authActions, isSessionLapsed } from "@magpie/api-utils";
import { Button, PageState, Spinner } from "@magpie/ui";

import { redirectIfUnauthenticated } from "../_lib/ensure-ok";

// A lapse that comes back this soon after a resume means the server still
// can't use the session the browser holds: show the error instead of looping.
const RESUME_COOLDOWN_MS = 10_000;
let lastResumeAt = 0;

/** The route group's error boundary. Two cases:
 * - a server read whose session was refused (the access cookie lapsed):
 *   resume the session in the browser, then re-render. Every page's server
 *   read throws this the same way, so no page handles a lapse itself;
 * - anything else: an error state whose "Try again" re-fetches the segment
 *   (`unstable_retry`; a bare `reset()` would re-render the same failure). */
export default function AppError({
  error,
  unstable_retry: retry,
}: {
  error: Error & { digest?: string };
  unstable_retry: () => void;
}) {
  const [resumeFailed, setResumeFailed] = useState(false);
  const lapsed = isSessionLapsed(error) && !resumeFailed;

  // The boundary swallows the render; the console keeps the evidence (and
  // the digest that matches the server log line).
  useEffect(() => {
    if (!isSessionLapsed(error)) console.error(error);
  }, [error]);

  if (lapsed) return <ResumeSession retry={retry} onFailed={() => setResumeFailed(true)} />;
  return (
    <PageState
      icon={ExclamationTriangleIcon}
      title="Something went wrong"
      subtitle="The page could not be loaded. Retry in a moment."
    >
      <Button size="sm" onClick={() => retry()}>
        Try again
      </Button>
    </PageState>
  );
}

/** Resumes the session through the request funnel (`/me` refreshes a lapsed
 * access cookie), then re-renders the segment with the new cookie. A session
 * that's really over goes to login. */
function ResumeSession({ retry, onFailed }: { retry: () => void; onFailed: () => void }) {
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    async function resume() {
      if (Date.now() - lastResumeAt < RESUME_COOLDOWN_MS) {
        onFailed();
        return;
      }
      const me = await authActions.me();
      if (redirectIfUnauthenticated(me)) return;
      if (me.status !== RESULT.OK) {
        onFailed();
        return;
      }
      lastResumeAt = Date.now();
      retry();
    }
    void resume();
  }, [retry, onFailed]);

  return (
    <div className="grid min-h-[50dvh] place-items-center" role="status">
      <Spinner className="h-6 w-6 text-muted" />
      <span className="sr-only">Checking your session…</span>
    </div>
  );
}
