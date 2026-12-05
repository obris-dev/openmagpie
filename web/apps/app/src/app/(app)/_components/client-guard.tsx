"use client";

import type { ReactNode } from "react";
import { Spinner } from "@magpie/ui";
import { useRequireAuth } from "@magpie/auth";

import { AppShell } from "./app-shell";
import { ServerUnavailable } from "./server-unavailable";

/** The fallback when the server could not resolve a session (a dead cookie,
 * an unreachable or failing API). useRequireAuth bounces a definite "signed
 * out" to login; a `failure` means /me could not answer, which must never
 * bounce a signed-in user, so it gets its own state instead of a spinner
 * forever. A page whose own server read was refused is the error boundary's
 * job ((app)/error.tsx resumes the session and re-renders), so the guard
 * only gates the shell. */
export function ClientGuard({ children }: { children: ReactNode }) {
  const { user, loading, failure } = useRequireAuth();

  if (failure && !user) return <ServerUnavailable reason={failure} />;

  if (loading || !user) {
    return (
      <main className="grid min-h-dvh place-items-center bg-canvas">
        <div role="status">
          <Spinner className="h-6 w-6 text-muted" />
          <span className="sr-only">Checking your session…</span>
        </div>
      </main>
    );
  }

  return <AppShell>{children}</AppShell>;
}
