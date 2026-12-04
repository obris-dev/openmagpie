"use client";

import type { ReactNode } from "react";
import type { AuthUser } from "@magpie/api-utils";
import { useAuthStore } from "@magpie/auth";

/** Hydrate the auth store from the SERVER-resolved user, during render, so
 * useUser sees a user on the first client frame and skips its /me. The write
 * is CLIENT-ONLY: during SSR this module-scope store is shared by every
 * concurrent request in the process, so a server-side write could seed one
 * user's render with another user's identity. */
export function SeedAuth({ user, children }: { user: AuthUser; children: ReactNode }) {
  if (typeof window !== "undefined" && useAuthStore.getState().user === null) {
    useAuthStore.setState({ user });
  }
  return <>{children}</>;
}
