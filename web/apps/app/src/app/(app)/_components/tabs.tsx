"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn, formatCount } from "@magpie/ui";

export type Tab = { label: string; href: string; count?: number };

/** A detail page's sub-views as tabs (see DESIGN.md, "Detail"): each tab is
 * its own route under the shared header, the current one underlined. */
export function Tabs({ tabs, label }: { tabs: Tab[]; label: string }) {
  const pathname = usePathname();
  return (
    <nav aria-label={label} className="border-b border-hairline">
      <ul className="-mb-px flex gap-6 overflow-x-auto">
        {tabs.map((tab) => {
          const current = pathname === tab.href;
          return (
            <li key={tab.href}>
              <Link
                href={tab.href}
                aria-current={current ? "page" : undefined}
                className={cn(
                  "flex items-center gap-1.5 whitespace-nowrap border-b-2 pb-2 text-sm font-medium",
                  current ? "border-accent text-foreground" : "border-transparent text-muted hover:text-foreground",
                )}
              >
                {tab.label}
                {tab.count !== undefined && <span className="tabular-nums text-muted">{formatCount(tab.count)}</span>}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
