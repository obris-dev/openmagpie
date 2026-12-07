"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn, formatCount } from "@magpie/ui";

export type Tab = { label: string; href: string; count?: number };

/** The one height a tab bar and a heading beside it share (a tab's label,
 * its 8px foot and its 2px underline), so their hairlines meet in one line.
 * Both read it from here; neither states it again. */
const TAB_ROW_HEIGHT = "h-[30px]";

/** A heading that sits level with a tab bar, like a detail page's "Details"
 * beside its tabs: the tab row's height with the hairline at its foot. */
export const TAB_ROW_HEADING = cn(
  TAB_ROW_HEIGHT,
  "flex items-end border-b border-hairline pb-2 text-base leading-5 font-semibold text-foreground",
);

/** A detail page's sub-views as tabs (see DESIGN.md, "Detail"): each tab is
 * its own route under the shared header, the current one underlined. The
 * bar keeps 16px under it, so every tab's content starts the same distance
 * below (the gap Details leaves under its heading); a tab adds none of its
 * own. */
export function Tabs({ tabs, label }: { tabs: Tab[]; label: string }) {
  const pathname = usePathname();
  return (
    <nav aria-label={label} className="mb-4 border-b border-hairline">
      {/* Wraps on a narrow screen rather than scrolling: a scroll box would
          clip each tab's focus ring. */}
      <ul className="-mb-px flex flex-wrap gap-x-6">
        {tabs.map((tab) => {
          const current = pathname === tab.href;
          return (
            <li key={tab.href}>
              <Link
                href={tab.href}
                aria-current={current ? "page" : undefined}
                className={cn(
                  TAB_ROW_HEIGHT,
                  "flex items-end gap-1.5 whitespace-nowrap rounded-t-sm border-b-2 pb-2 text-sm font-medium",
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
