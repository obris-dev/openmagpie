"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { apiFetch, apiRoutes, webRoutes } from "@magpie/api-utils";
import { useAuthStore } from "@magpie/auth";
import { resetAnalytics } from "@magpie/ui/analytics";

/**
 * Hit POST /v1/auth/session/logout (revokes the session server-side and clears both
 * session cookies), forget the analytics identity, clear the in-memory
 * Zustand store, and bounce to /login. The shell's Sign out links here.
 */
export function LogoutPage() {
  const router = useRouter();
  const clear = useAuthStore((s) => s.clear);

  useEffect(() => {
    let cancelled = false;
    async function signOut() {
      try {
        await apiFetch(apiRoutes.auth.logout, { method: "POST" });
      } catch {
        // Server unreachable / already logged out: local cleanup still
        // matters, so don't bail.
      }
      // Local cleanup runs unconditionally: if the user navigated away
      // mid-logout we still don't want a stale `user` in the store or their
      // identity on later analytics events. Only the navigation is gated on
      // `cancelled`, since routing to /login after they left would be rude.
      resetAnalytics();
      clear();
      if (!cancelled) router.replace(webRoutes.login);
    }
    void signOut();
    return () => {
      cancelled = true;
    };
  }, [clear, router]);

  return (
    <div className="flex min-h-dvh items-center justify-center text-sm text-ink/60 dark:text-paper/60">
      Signing out…
    </div>
  );
}
