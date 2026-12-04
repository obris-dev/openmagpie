import type { ReactNode } from "react";
import { cookies } from "next/headers";
import { AUTH_COOKIE_NAME, RESULT } from "@magpie/api-utils";
import { fetchMeResultWithCookie } from "@magpie/api-utils/server";

import { AppShell } from "./_components/app-shell";
import { ClientGuard } from "./_components/client-guard";
import { SeedAuth } from "./_components/seed-auth";

/** The signed-in area, resolved on the SERVER: middleware already bounced
 * cookie-less requests, so the common case is one /me with the forwarded
 * cookie and a shell rendered with the user in hand. Every other outcome
 * (dead session, unreachable API) falls through to the client guard, which
 * owns those edges. A hosted deployment never gets here: the middleware
 * rewrites every route to the self-host page. */
export default async function AppLayout({ children }: { children: ReactNode }) {
  const session = (await cookies()).get(AUTH_COOKIE_NAME);
  const me = session ? await fetchMeResultWithCookie(`${AUTH_COOKIE_NAME}=${session.value}`) : null;
  if (me?.status === RESULT.OK) {
    return (
      <SeedAuth user={me.user}>
        <AppShell>{children}</AppShell>
      </SeedAuth>
    );
  }
  return <ClientGuard>{children}</ClientGuard>;
}
