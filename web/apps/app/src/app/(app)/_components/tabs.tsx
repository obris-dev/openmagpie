"use client";

import { useEffect, useRef, type MouseEvent } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronLeftIcon, ChevronRightIcon } from "@heroicons/react/20/solid";
import { CompactCount, cn } from "@magpie/ui";

import { isPlainClick } from "@/app/_lib/plain-click";
import { useScrollRow } from "@/app/_lib/use-scroll-row";

/** One tab. `current` says whether it's the open one when the page knows
 * better than its path (tabs that differ by query, like a step's outcomes);
 * left out, the tab whose `href` is the path is current. */
export type Tab = { label: string; href: string; count?: number; current?: boolean };

/** The one height a tab bar and a heading beside it share (a tab's label,
 * its 8px foot and its 2px underline), so their hairlines meet in one line.
 * Both read it from here; neither states it again. On a phone a tab is 44px
 * tall (a touch target; nothing sits beside the bar there). */
const TAB_ROW_HEIGHT = "h-[30px]";
const TAB_HEIGHT = cn(TAB_ROW_HEIGHT, "max-sm:h-11 max-sm:min-w-11");

/** A heading that sits level with a tab bar, like a detail page's "Details"
 * beside its tabs: the tab row's height with the hairline at its foot. */
export const TAB_ROW_HEADING = cn(
  TAB_ROW_HEIGHT,
  "flex items-end border-b border-hairline pb-2 text-base leading-5 font-semibold text-foreground",
);

/** Below `lg` a detail page stacks Details above its tabs (DESIGN.md,
 * "Detail"), so the tabs can open below the fold. */
const STACKED = "(max-width: 63.999rem)";

/** A detail page's sub-views as tabs (see DESIGN.md, "Detail"): each tab is
 * its own route under the shared header, the current one underlined. The
 * bar keeps 16px under it, so every tab's content starts the same distance
 * below (the gap Details leaves under its heading); a tab adds none of its
 * own. Tabs that don't fit (a step's outcomes on a phone) scroll sideways in
 * one row (`useScrollRow`): the open tab is kept in view, and an edge with
 * more tabs past it fades under an arrow that scrolls the row.
 *
 * Tabs that differ only by query (a step's outcomes) can switch in place
 * (`prepare`): a plain click doesn't navigate; the bar waits for the page
 * to get that tab ready (its first page read), then changes the URL
 * (`history.pushState`, which the router syncs with `useSearchParams`), so
 * whatever reads the query renders the new tab, all at once, with no server
 * render and no jump. A switch still waiting is dropped when you move on:
 * a later tab click aborts it (and its read), so does leaving the page, and
 * if the URL changed meanwhile (a run opened, Back) the switch is skipped.
 * Every tab stays a real link: a new-tab click (a modifier key)
 * opens it, and Back, Forward and a copied link work as for any URL. */
export function Tabs({
  tabs,
  label,
  reveal = false,
  prepare,
}: {
  tabs: Tab[];
  label: string;
  /** On a stacked layout, where the bar may sit below the fold: scroll the
   * page to it when the page opens on a tab other than the first (a link to
   * one, like a step's count). */
  reveal?: boolean;
  /** Switch in place: get the tab with this `href` ready; the bar changes
   * the URL when it resolves. `signal` aborts when the switch is dropped. */
  prepare?: (href: string, signal: AbortSignal) => Promise<void>;
}) {
  const pathname = usePathname();
  const bar = useRef<HTMLElement>(null);
  const opened = useRef(false);
  // The switch still waiting, if any.
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);

  const openHref = tabs.find((tab) => tab.current ?? pathname === tab.href)?.href;
  const firstHref = tabs[0]?.href;
  const { row, more, measure, scrollBy } = useScrollRow(
    openHref,
    tabs.map((tab) => `${tab.href} ${tab.label} ${tab.count ?? ""}`).join("\n"),
  );

  // The bar itself in view on a stacked layout (a bar that asks), once:
  // when the page opened on a tab past the first.
  useEffect(() => {
    if (opened.current) return;
    opened.current = true;
    const chosen = openHref !== undefined && openHref !== firstHref;
    if (reveal && chosen && window.matchMedia(STACKED).matches) bar.current?.scrollIntoView({ block: "start" });
  }, [openHref, firstHref, reveal]);

  const select = async (event: MouseEvent<HTMLAnchorElement>, href: string) => {
    if (!prepare || !isPlainClick(event)) return;
    event.preventDefault();
    pending.current?.abort();
    const switching = new AbortController();
    pending.current = switching;
    const from = window.location.href;
    await prepare(href, switching.signal);
    if (switching.signal.aborted) return;
    pending.current = null;
    // Moved on meanwhile (a run opened, Back): this switch is stale.
    if (window.location.href !== from) return;
    window.history.pushState(null, "", href);
  };

  return (
    <nav ref={bar} aria-label={label} className="relative mb-4 scroll-mt-18 border-b border-hairline">
      {/* One row that scrolls when it overflows (the scrollbar hidden: the
          arrows and a swipe move it). A scroll box clips what pokes out of
          it, so each tab's focus ring is drawn inside the tab. */}
      <ul
        ref={row}
        onScroll={measure}
        className="-mb-px flex gap-x-6 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      >
        {tabs.map((tab) => {
          const current = tab.current ?? pathname === tab.href;
          return (
            <li key={tab.href} className="shrink-0">
              <Link
                href={tab.href}
                onClick={(event) => void select(event, tab.href)}
                aria-current={current ? "page" : undefined}
                className={cn(
                  TAB_HEIGHT,
                  "flex items-end justify-center gap-1.5 whitespace-nowrap rounded-t-sm border-b-2 pb-2 text-sm font-medium",
                  "focus-visible:-outline-offset-2",
                  current ? "border-accent text-foreground" : "border-transparent text-muted hover:text-foreground",
                )}
              >
                {tab.label}
                {tab.count !== undefined && <CompactCount n={tab.count} className="tabular-nums text-muted" />}
              </Link>
            </li>
          );
        })}
      </ul>
      {more.before && <EdgeArrow side="before" onClick={() => scrollBy(-1)} />}
      {more.after && <EdgeArrow side="after" onClick={() => scrollBy(1)} />}
    </nav>
  );
}

/** An edge of the tab row with more tabs past it: a fade from the page's
 * ground and an arrow that scrolls that way. Out of the tab order and hidden
 * from screen readers: a keyboard reaches every tab by Tab (the browser
 * scrolls each into view), a screen reader lists them all. */
function EdgeArrow({ side, onClick }: { side: "before" | "after"; onClick: () => void }) {
  const Icon = side === "before" ? ChevronLeftIcon : ChevronRightIcon;
  return (
    <button
      type="button"
      tabIndex={-1}
      aria-hidden
      // Not even on a click: focus would land on something hidden from
      // screen readers.
      onMouseDown={(event) => event.preventDefault()}
      onClick={onClick}
      className={cn(
        "absolute top-0 bottom-px flex w-11 items-center text-muted hover:text-foreground",
        side === "before"
          ? "left-0 justify-start bg-linear-to-r from-canvas from-60% to-transparent"
          : "right-0 justify-end bg-linear-to-l from-canvas from-60% to-transparent",
      )}
    >
      <Icon className="size-5" />
    </button>
  );
}
