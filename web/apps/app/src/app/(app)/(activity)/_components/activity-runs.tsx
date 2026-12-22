"use client";

import type { MouseEvent, ReactNode } from "react";
import Link from "next/link";
import { EyeIcon, RssIcon } from "@heroicons/react/16/solid";
import {
  RESULT,
  activityActions,
  webRoutes,
  type ActivityList,
  type ActivityView,
  type ApiResult,
  type RangeView,
} from "@magpie/api-utils";
import type { ActivityListResponse } from "@magpie/schema";
import { EmptyState, MetaLine, Skeleton, StatusDot, cn } from "@magpie/ui";

import { isPlainClick } from "@/app/_lib/plain-click";
import { ABOVE_ROW_LINK, LINK_ROW, ROW_LINK, ROW_LINK_ATTR } from "@/app/_lib/row-link";
import { TOUCH_TARGET } from "@/app/_lib/touch";
import type { RowOpener } from "@/app/_lib/use-run-in-url";
import { useKeysetList } from "@/app/_lib/use-keyset-list";
import { ListFooter } from "../../_components/list-footer";
import { OutboundLink } from "../../_components/outbound-link";
import { runTitle } from "../../watches/_lib/run-rows";
import { RunWhen } from "../../watches/_components/step-runs";
import {
  LISTS,
  activityRowsOf,
  emptyListTitle,
  rowStatus,
  type ActivityRow,
  type MissingStep,
} from "../_lib/activity-rows";
import { AddStepButton, type AddableWatch } from "./add-step-button";

/** How a row opens its run's drawer: the link (`?run=<id>`, a real URL, so a
 * new tab works) and what a plain click does instead of navigating. */
export type ActivityOpener = RowOpener<ActivityRow>;

async function readRows(
  list: ActivityList,
  after: string | null,
  view: ActivityView,
): Promise<ApiResult<ReturnType<typeof activityRowsOf>>> {
  const res = await activityActions.list(list, after, view);
  return res.status === RESULT.OK ? { status: RESULT.OK, data: activityRowsOf(res.data) } : res;
}

/** One Activity list, newest first: each run's post (its title linking out
 * to it), its watch and feed (each after its icon, linking to its page) and
 * the run's time, named, and what the run was as a dot and a word. The rest of the row opens the run's drawer; a row
 * whose step was removed since opens nothing (its drawer is the step's). */
export function ActivityRuns({
  list,
  view,
  range,
  rangeQuery,
  total,
  watchPaused,
  missing,
  addable,
  initialPage,
  opener,
}: {
  list: ActivityList;
  /** The range and watch every page is read with. */
  view: ActivityView;
  /** How the page's range ends a sentence ("in the last 7 days"), for an empty list. */
  range: string;
  /** The page's range as its URL has it, which a watch's link keeps. */
  rangeQuery: RangeView;
  /** How many rows the list holds (its figure), for the footer; unknown
   * when the figures couldn't be read. */
  total?: number;
  /** Narrowed to a paused watch: an empty Waiting says Paused. */
  watchPaused: boolean;
  /** The kind of step no watch has, which this list can't fill without: an
   * empty list says so, with a button to add one (to `addable`'s watches). */
  missing: MissingStep | null;
  addable: readonly AddableWatch[];
  initialPage: ActivityListResponse | null;
  opener: ActivityOpener;
}) {
  // A tab the page didn't open on has no server page: it reads its own.
  const rows = useKeysetList<ActivityRow>(
    initialPage ? activityRowsOf(initialPage) : null,
    (after) => readRows(list, after, view),
    { loadFirst: true },
  );
  const { items, failed } = rows;
  return (
    <div>
      {items === null && !failed && (
        <div className="space-y-3" role="status">
          <span className="sr-only">Loading {LISTS[list].noun.many}…</span>
          <Skeleton className="h-5 w-full" />
          <Skeleton className="h-5 w-2/3" />
        </div>
      )}
      {items !== null &&
        items.length === 0 &&
        (missing ? (
          <EmptyState title={missing.title}>
            {/* No watch to add it to (unread): the fact alone, no empty slot. */}
            {addable.length > 0 && <AddStepButton label={missing.label} add={missing.role} addable={addable} />}
          </EmptyState>
        ) : (
          <EmptyState title={emptyListTitle(list, range, { watchPaused })} />
        ))}
      {items !== null && items.length > 0 && (
        <ul className="divide-y divide-hairline">
          {items.map((row) => (
            <ActivityItem key={row.run.id} row={row} list={list} rangeQuery={rangeQuery} opener={opener} />
          ))}
        </ul>
      )}
      <ListFooter shown={items?.length ?? 0} total={total} noun={LISTS[list].noun} {...rows} />
    </div>
  );
}

/** A name in a row's meta line that links to its page, after its icon: as a
 * step's counts on a watch's page, above the row's own link, underlined on
 * hover, with a hit area a finger can take. */
function MetaLink({ href, icon: Icon, children }: { href: string; icon: typeof EyeIcon; children: ReactNode }) {
  return (
    <Link
      href={href}
      className={cn(
        TOUCH_TARGET,
        ABOVE_ROW_LINK,
        "inline-flex items-center gap-1 rounded-sm hover:text-foreground hover:underline",
      )}
    >
      <Icon aria-hidden className="size-3.5 shrink-0" />
      {children}
    </Link>
  );
}

function ActivityItem({
  row,
  list,
  rangeQuery,
  opener,
}: {
  row: ActivityRow;
  /** The list it's on: an Entered row says when its post came in, the time that list goes by. */
  list: ActivityList;
  rangeQuery: RangeView;
  opener: ActivityOpener;
}) {
  const { run, post, feedName, watch, step } = row;
  const when = LISTS[list].time(run);
  const title = runTitle(row);
  const href = opener.href(run.id);
  const open = (event: MouseEvent<HTMLAnchorElement>) => {
    if (!isPlainClick(event)) return;
    event.preventDefault();
    opener.open(row, href);
  };
  return (
    <li className={cn(step && LINK_ROW, "flex min-w-0 items-start gap-4 py-3 first:pt-0")}>
      {step && (
        <a href={href} onClick={open} {...ROW_LINK_ATTR} className={ROW_LINK}>
          <span className="sr-only">Details: {title}</span>
        </a>
      )}
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-foreground [overflow-wrap:anywhere]">
          {post?.url ? (
            <OutboundLink href={post.url} clamp className={ABOVE_ROW_LINK}>
              {title}
            </OutboundLink>
          ) : (
            <span className="line-clamp-2">{title}</span>
          )}
        </p>
        <MetaLine
          className="mt-0.5 text-xs text-muted"
          items={[
            ...(watch
              ? [
                  {
                    key: "watch",
                    content: (
                      <MetaLink href={webRoutes.watch(watch.id, rangeQuery)} icon={EyeIcon}>
                        {watch.name}
                      </MetaLink>
                    ),
                  },
                ]
              : []),
            ...(post && feedName
              ? [
                  {
                    key: "feed",
                    content: (
                      <MetaLink href={webRoutes.feed(post.feed_id)} icon={RssIcon}>
                        {feedName}
                      </MetaLink>
                    ),
                  },
                ]
              : []),
            ...(when ? [{ key: "when", content: <RunWhen when={when} /> }] : []),
          ]}
        />
      </div>
      <StatusDot className="shrink-0 pt-0.5 text-sm" {...rowStatus(row)} />
    </li>
  );
}
