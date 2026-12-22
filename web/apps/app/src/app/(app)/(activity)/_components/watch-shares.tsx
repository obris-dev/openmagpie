"use client";

import { useState } from "react";
import Link from "next/link";
import { EyeIcon, MagnifyingGlassIcon } from "@heroicons/react/16/solid";
import { webRoutes, type ActivityList, type ActivityPageView } from "@magpie/api-utils";
import type { ActivityWatchFigures } from "@magpie/schema";
import { CompactCount, MetaLine, cn, fieldClasses, formatCount } from "@magpie/ui";

import { SHARES_SHOWN, shareRows, sharesCount } from "../_lib/activity-figures";
import { LISTS, STAGE } from "../_lib/activity-rows";

/** The figures a row counts after its watch's name, in this order. */
const ROW_COUNTS = [STAGE.FILTERED_OUT, STAGE.DELIVERED, STAGE.FAILED] as const;

/** A one-line row's height in pixels: its 20px line (`leading-5`), 16px of
 * padding and the 1px hairline under it. All watches is always one line; a
 * watch's row is too from `sm`, and on a phone puts its counts on a second
 * 16px line (`leading-4`) 2px under the name: 55px. The box is sized in rows
 * from these, so its last row shows cut in half at either width. */
const ROW_PX = 37;

/** A row of the box, the link and its look: the picked watch holds the tint.
 * Its focus ring draws inside it, since the box scrolls and the card clips. */
const ROW =
  "flex items-center px-4 py-2 text-sm leading-5 text-foreground hover:bg-wash/60 focus-visible:-outline-offset-2";

/** Activity's watch selector, the card's "By watch" (DESIGN.md, "Activity"):
 * a row per watch with something in the range (its name and how many posts
 * entered it, a bar of how its finished runs split, then the counts), most
 * of the picked figure first, under "All watches", always on top. A row
 * narrows the page to its watch; the one the page shows is tinted (All
 * watches until a watch is picked), a picked watch kept just under it. The
 * box holds All watches and `SHARES_SHOWN` and a half watches (the half says
 * it scrolls) and scrolls past them, so it never grows the card; with more
 * watches than `SHARES_SHOWN`, a search at its top narrows the rows. It lists
 * at most `SHARES_CAP` (`shareRows`), the search finding the rest. On a phone
 * the bar folds away. */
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
  const searching = query.trim() !== "";
  const { shown, unshown } = shareRows(watches, picked, watchId, query);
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
              className={fieldClasses(false, "h-8 py-1 pl-8")}
            />
          </label>
        )}
      </div>
      <ul
        // All watches, then SHARES_SHOWN and a half watch rows at this
        // width's height (`--watch-row`: 55px on a phone, ROW_PX from `sm`).
        className="divide-y divide-hairline overflow-y-auto border-t border-hairline [--watch-row:55px] sm:[--watch-row:37px]"
        style={{ maxHeight: `calc(${ROW_PX}px + ${SHARES_SHOWN + 0.5} * var(--watch-row))` }}
      >
        <li>
          <Link
            href={href()}
            scroll={false}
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
          const parts = ROW_COUNTS.filter((key) => (figures[key] ?? 0) > 0);
          const current = watch.id === watchId;
          return (
            <li key={watch.id}>
              <Link
                href={href(watch.id)}
                scroll={false}
                aria-current={current ? "page" : undefined}
                className={cn(
                  ROW,
                  // A phone: the name on one line, the counts on the next.
                  "grid grid-cols-1 gap-x-4 gap-y-0.5 sm:grid-cols-[minmax(0,1.4fr)_minmax(4rem,1fr)_auto] sm:gap-y-0",
                  current && "bg-wash/70",
                )}
              >
                <span className="flex min-w-0 items-center gap-1.5">
                  <EyeIcon aria-hidden className="size-3.5 shrink-0 text-muted" />
                  <span className={cn("truncate", current && "font-medium")}>{watch.name}</span>
                  <span className="shrink-0 text-muted">
                    (<CompactCount n={figures.entered ?? 0} /> {LISTS.entered.label.toLowerCase()})
                  </span>
                </span>
                <span aria-hidden className="hidden h-1.5 overflow-hidden rounded-full bg-hairline sm:flex">
                  {parts.map((key) => (
                    <span key={key} style={{ flex: figures[key] ?? 0, background: LISTS[key].color }} />
                  ))}
                </span>
                <MetaLine
                  className="text-xs leading-4 whitespace-nowrap text-muted tabular-nums"
                  items={ROW_COUNTS.map((key) => ({
                    key,
                    content: (
                      <span className={key === STAGE.FAILED && (figures.failed ?? 0) > 0 ? "text-danger" : undefined}>
                        <CompactCount n={figures[key] ?? 0} />
                        {"\u00a0"}
                        {LISTS[key].label.toLowerCase()}
                      </span>
                    ),
                  }))}
                />
              </Link>
            </li>
          );
        })}
        {searching && shown.length === 0 && <li className="px-4 py-2 text-sm text-muted">No watches match</li>}
        {unshown > 0 && (
          <li className="px-4 py-2 text-sm text-muted">
            {searching ? "Narrow the search" : "Search"} to find the other {formatCount(unshown)}
          </li>
        )}
      </ul>
    </nav>
  );
}
