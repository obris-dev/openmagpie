"use client";

import { useEffect, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { BoltIcon, EyeIcon, RssIcon } from "@heroicons/react/24/outline";
import { Sidebar, ThemeToggle } from "@magpie/ui";
import { identifyUser } from "@magpie/ui/analytics";
import { webRoutes } from "@magpie/api-utils";
import { useUser } from "@magpie/auth";

import { SETTINGS_BACK, SETTINGS_TITLE, isWithin, settingsSections } from "../settings/_lib/settings-areas";

/** The signed-in chrome: sidebar nav + header. One nav item per domain
 * section; Settings opens from the profile menu, and on its pages the
 * sidebar holds Settings' own areas with "Back to app" (Linear's pattern). */
export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { user } = useUser();
  const userId = user?.id;
  const userEmail = user?.email;
  // Names the person behind this browser's pageviews: the same id the
  // server's events for them use. Nothing without a key in the build.
  useEffect(() => {
    if (userId) identifyUser({ id: userId, email: userEmail });
  }, [userId, userEmail]);

  const inSettings = isWithin(pathname, webRoutes.settings);
  const navigation = inSettings
    ? settingsSections(pathname)
    : [
        {
          items: [
            { name: "Activity", href: webRoutes.home, icon: BoltIcon, current: pathname === webRoutes.home },
            { name: "Feeds", href: webRoutes.feeds, icon: RssIcon, current: pathname.startsWith(webRoutes.feeds) },
            { name: "Watches", href: webRoutes.watches, icon: EyeIcon, current: pathname.startsWith(webRoutes.watches) },
          ],
        },
      ];

  return (
    <Sidebar
      navigation={navigation}
      back={inSettings ? { name: SETTINGS_BACK, href: webRoutes.home } : undefined}
      navLabel={inSettings ? SETTINGS_TITLE : "Main"}
      userNavigation={[
        { name: SETTINGS_TITLE, href: webRoutes.settings },
        { name: "Sign out", href: webRoutes.logout },
      ]}
      account={{ email: user?.email }}
      homeHref={webRoutes.home}
      headerActions={<ThemeToggle />}
    >
      {children}
    </Sidebar>
  );
}
