"use client";

import { useState } from "react";
import Link from "next/link";
import { EyeIcon, MagnifyingGlassIcon } from "@heroicons/react/16/solid";
import { webRoutes, type ActivityList, type ActivityPageView } from "@magpie/api-utils";
import type { ActivityWatchFigures } from "@magpie/schema";
import { cn, fieldClasses, formatCount, matchesWords } from "@magpie/ui";

import {
  FIGURE_COLOR,
  SHARES_CAP,
  SHARES_SHOWN,
  filteredShare,
  sharesCount,
  sortShares,
} from "../_lib/activity-figures";

/** A row of the box, the link and its look: the picked watch holds the tint. */
const ROW = "flex items-center gap-4 px-4 py-2 text-[13px] text-foreground hover:bg-wash/60";

/** Activity's watch selector, the card's "By watch" (DESIGN.md, "Activity"):
 * a row per watch with something in the range, Resend-style (its name and
 * how many posts entered it, a bar of what became of them, then the numbers),
 * most of the picked figure first, under "All watches", always on top. A row
 * narrows the page to its watch; the one the page shows is tinted (All
 * watches until a watch is picked), a picked watch kept just under it. The box holds
 * `SHARES_SHOWN` and a half rows (the half says it scrolls) and scrolls past them, so it never grows the card;
 * with more watches than that, a search at its top narrows the rows. It lists
 * at most `SHARES_CAP`, the search finding the rest. On a
 * phone the bar folds away. */
export function WatchShares({
  watches,
  picked,
  watchId,
  view,
}: {
  watches: readonly ActivityWatchFigures[];
  /** The figure picked: the rows run most of it first. */
  picked: ActivityList;
  /** The watch the page is narrowed to, if any. */
  watchId: string | undefined;
  /** The page's view (tab and range), which a row keeps. */
  view: ActivityPageView;
}) {
  const [query, setQuery] = useState("");
  const searchable = watches.length > SHARES_SHOWN;
  // The picked watch first, under "All watches": in view however long the box.
  const rows = sortShares(watches, picked)
    .filter((watch) => !query.trim() || matchesWords(watch.name, query))
    .sort((a, b) => Number(b.id === watchId) - Number(a.id === watchId));
  // At most SHARES_CAP rows; the search covers them all.
  const shown = rows.slice(0, SHARES_CAP);
  const unshown = rows.length - shown.length;
  const href = (watch?: string) => webRoutes.activity({ ...view, watch, run: undefined });
  return (
    <nav aria-label="Watches">
      <div className="flex items-center gap-3 px-4 pt-2.5 pb-1">
        <p className="shrink-0 text-xs text-muted">
          By watch <span aria-hidden>|</span>{" "}
          <span aria-live="polite" className="tabular-nums">
            {sharesCount(shown.length, watches.length)}
          </span>
        </p>
        {searchable && (
          <label className="relative ml-auto w-full max-w-56">
            <span className="sr-only">Search watches</span>
            <MagnifyingGlassIcon aria-hidden className="pointer-events-none absolute inset-y-0 left-2.5 my-auto size-3.5 text-muted" />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search watches"
              className={fieldClasses(false, "h-8 py-1 pl-8 text-[13px]")}
            />
          </label>
        )}
      </div>
      {/* SHARES_SHOWN and a half rows tall (36.5px each): the half row
          says the box scrolls. */}
      <ul className="max-h-[12.625rem] divide-y divide-hairline overflow-y-auto border-t border-hairline">
        <li>
          <Link
            href={href()}
            aria-current={watchId ? undefined : "page"}
            className={cn(ROW, !watchId && "bg-wash/70 font-medium")}
          >
            <span className="flex min-w-0 items-center gap-1.5">
              <EyeIcon aria-hidden className="size-3.5 shrink-0 text-muted" />
              All watches
            </span>
          </Link>
        </li>
        {shown.map((watch) => {
          const figures = watch.figures ?? { entered: 0, filtered_out: 0, delivered: 0, failed: 0, waiting: 0 };
          const share = filteredShare(figures);
          const parts = (["filtered_out", "delivered", "failed"] as const).filter((key) => (figures[key] ?? 0) > 0);
          const current = watch.id === watchId;
          return (
            <li key={watch.id}>
              <Link
                href={href(watch.id)}
                aria-current={current ? "page" : undefined}
                className={cn(
                  ROW,
                  "grid grid-cols-[minmax(0,1fr)_auto] sm:grid-cols-[minmax(0,1.4fr)_minmax(4rem,1fr)_auto]",
                  current && "bg-wash/70",
                )}
              >
                <span className="flex min-w-0 items-center gap-1.5">
                  <EyeIcon aria-hidden className="size-3.5 shrink-0 text-muted" />
                  <span className={cn("truncate", current && "font-medium")}>{watch.name}</span>
                  <span className="shrink-0 text-muted">({formatCount(figures.entered ?? 0)} entered)</span>
                </span>
                <span aria-hidden className="hidden h-1.5 overflow-hidden rounded-full bg-hairline sm:flex">
                  {parts.map((key) => (
                    <span key={key} style={{ flex: figures[key] ?? 0, background: FIGURE_COLOR[key] }} />
                  ))}
                </span>
                <span className="flex gap-3 text-xs whitespace-nowrap text-muted tabular-nums">
                  {share !== null && <span>{share}% filtered out</span>}
                  <span>{formatCount(figures.delivered ?? 0)} delivered</span>
                  <span className={(figures.failed ?? 0) > 0 ? "text-danger" : undefined}>
                    {formatCount(figures.failed ?? 0)} failed
                  </span>
                </span>
              </Link>
            </li>
          );
        })}
        {rows.length === 0 && <li className="px-4 py-2 text-[13px] text-muted">No watches match</li>}
        {unshown > 0 && (
          <li className="px-4 py-2 text-[13px] text-muted">
            {query.trim() ? "Narrow the search" : "Search"} to find the other {formatCount(unshown)}
          </li>
        )}
      </ul>
    </nav>
  );
}
