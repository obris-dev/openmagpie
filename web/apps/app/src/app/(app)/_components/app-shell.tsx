"use client";

import { useEffect, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { BoltIcon, EyeIcon, RssIcon } from "@heroicons/react/24/outline";
import { Sidebar, ThemeToggle } from "@magpie/ui";
import { identifyUser } from "@magpie/ui/analytics";
import { webRoutes } from "@magpie/api-utils";
import { useUser } from "@magpie/auth";

/** The signed-in chrome: sidebar nav + header. One nav item per domain
 * section; settings live in the profile menu. */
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

  const navigation = [
    { name: "Activity", href: webRoutes.home, icon: BoltIcon, current: pathname === webRoutes.home },
    { name: "Feeds", href: webRoutes.feeds, icon: RssIcon, current: pathname.startsWith(webRoutes.feeds) },
    { name: "Watches", href: webRoutes.watches, icon: EyeIcon, current: pathname.startsWith(webRoutes.watches) },
  ];

  return (
    <Sidebar
      navigation={navigation}
      userNavigation={[
        { name: "Settings", href: webRoutes.settings },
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
