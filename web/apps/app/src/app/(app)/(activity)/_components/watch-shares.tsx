import Link from "next/link";
import { EyeIcon } from "@heroicons/react/16/solid";
import { webRoutes, type ActivityPageView } from "@magpie/api-utils";
import type { ActivityWatchFigures } from "@magpie/schema";
import { formatCount } from "@magpie/ui";

import { FIGURE_COLOR, filteredShare } from "../_lib/activity-figures";

/** A watch's share of the range, Resend-style (DESIGN.md, "Activity"): its
 * name and what its filters judged, a bar of what became of it (filtered
 * out, delivered, failed), then the numbers. The row narrows the page to the
 * watch, as the watch filter does. On a phone the bar folds away. */
export function WatchShares({ watches, view }: { watches: readonly ActivityWatchFigures[]; view: ActivityPageView }) {
  const rows = [...watches].sort((a, b) => (b.figures?.judged ?? 0) - (a.figures?.judged ?? 0));
  return (
    <div>
      <p className="px-4 pt-2.5 pb-1 text-xs text-muted">By watch</p>
      <ul className="divide-y divide-hairline">
        {rows.map((watch) => {
          const figures = watch.figures ?? { judged: 0, filtered_out: 0, delivered: 0, failed: 0, waiting: 0 };
          const share = filteredShare(figures);
          const parts = (["filtered_out", "delivered", "failed"] as const).filter((key) => (figures[key] ?? 0) > 0);
          return (
            <li key={watch.id}>
              <Link
                href={webRoutes.activity({ ...view, watch: watch.id, run: undefined })}
                className={`grid grid-cols-[minmax(0,1fr)_auto] items-center gap-4 px-4 py-2 text-[13px] text-foreground hover:bg-wash/60 sm:grid-cols-[minmax(0,1.4fr)_minmax(4rem,1fr)_auto]`}
              >
                <span className="flex min-w-0 items-center gap-1.5">
                  <EyeIcon aria-hidden className="size-3.5 shrink-0 text-muted" />
                  <span className="truncate">{watch.name}</span>
                  <span className="shrink-0 text-muted">({formatCount(figures.judged ?? 0)} judged)</span>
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
      </ul>
    </div>
  );
}
