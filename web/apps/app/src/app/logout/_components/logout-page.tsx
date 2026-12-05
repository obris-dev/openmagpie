"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ExclamationTriangleIcon } from "@heroicons/react/24/outline";
import { authActions, webRoutes } from "@magpie/api-utils";
import { useAuthStore } from "@magpie/auth";
import { Button } from "@magpie/ui";
import { resetAnalytics } from "@magpie/ui/analytics";

const PHASE = {
  SIGNING_OUT: "signing_out",
  FAILED: "failed",
} as const;
type Phase = (typeof PHASE)[keyof typeof PHASE];

/**
 * POST /v1/auth/session/logout, which revokes the session server-side and
 * clears its cookies. Only once the server confirms does the page forget the
 * analytics identity, clear the auth store, and go to /login. If the server
 * can't be reached or refuses, the session is still live (its cookies are
 * still set), so the page says so and offers a retry rather than pretending
 * the user is signed out. The shell's Sign out links here.
 */
export function LogoutPage() {
  const router = useRouter();
  const clear = useAuthStore((s) => s.clear);
  const [phase, setPhase] = useState<Phase>(PHASE.SIGNING_OUT);
  const [retrying, setRetrying] = useState(false);
  const mounted = useRef(true);

  // What the server's answer means here. Runs only after the POST settles.
  const settle = useCallback(
    (signedOut: boolean) => {
      if (!signedOut) {
        setPhase(PHASE.FAILED);
        return;
      }
      resetAnalytics();
      clear();
      router.replace(webRoutes.login);
    },
    [clear, router],
  );

  useEffect(() => {
    mounted.current = true;
    async function signOut() {
      const signedOut = await authActions.logout();
      if (mounted.current) settle(signedOut);
    }
    void signOut();
    return () => {
      mounted.current = false;
    };
  }, [settle]);

  async function retry() {
    setRetrying(true);
    const signedOut = await authActions.logout();
    if (!mounted.current) return;
    setRetrying(false);
    settle(signedOut);
  }

  if (phase === PHASE.SIGNING_OUT) {
    return (
      <div className="flex min-h-dvh items-center justify-center text-sm text-ink/60 dark:text-paper/60">
        Signing out…
      </div>
    );
  }

  return (
    <main className="grid min-h-dvh place-items-center bg-canvas p-6">
      <div className="w-full max-w-sm rounded-lg bg-surface p-8 text-center shadow">
        <ExclamationTriangleIcon aria-hidden className="mx-auto h-10 w-10 text-faint" />
        <h1 role="alert" className="mt-4 text-lg font-semibold text-foreground">
          Couldn&apos;t sign you out
        </h1>
        <p className="mt-2 text-sm text-muted">
          We couldn&apos;t end your session, so you&apos;re still signed in. Please try again.
        </p>
        <Button onClick={() => void retry()} loading={retrying} fullWidth className="mt-5">
          Try again
        </Button>
        <Link href={webRoutes.home} className="mt-3 inline-block text-sm text-muted hover:text-foreground">
          Back to OpenMagpie
        </Link>
      </div>
    </main>
  );
}
