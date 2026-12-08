"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { watchActions, webRoutes } from "@magpie/api-utils";
import type { WatchRunSummary, WatchView } from "@magpie/schema";
import {
  Button,
  CompactCount,
  DescriptionList,
  LocalTime,
  StatusDot,
  TIME_FORMAT,
  useNotification,
} from "@magpie/ui";

import { ensureOk } from "@/app/_lib/ensure-ok";
import { windowLabel } from "@/app/_lib/activity-window";
import { activeStatus } from "@/app/_lib/status";
import { PageFrame } from "../../_components/page-frame";
import { HEADER_BUTTON_CLASS, PageHeader } from "../../_components/page-header";
import { TAB_ROW_HEADING, Tabs } from "../../_components/tabs";
import { WatchContext } from "../_lib/watch-context";
import { DeleteWatchDialog } from "./delete-watch-dialog";

/** One watch's frame (see DESIGN.md, "Detail"), built like a feed's: the
 * header with Pause / Resume and Delete, the Details column, and the Steps /
 * Feeds tabs over the current tab. Kept mounted while the tabs change, and
 * the one holder of the watch: the tabs read it through WatchContext. */
export function WatchShell({
  initialWatch,
  summary,
  children,
}: {
  initialWatch: WatchView;
  summary: WatchRunSummary | null;
  children: ReactNode;
}) {
  const notify = useNotification();
  const [watch, setWatch] = useState(initialWatch);
  const [switching, setSwitching] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const status = activeStatus(watch.is_active);
  const stepCount = watch.actions?.length ?? 0;
  const feedCount = watch.feeds?.length ?? 0;

  async function setActive(active: boolean) {
    setSwitching(true);
    const res = await watchActions.setActive(watch.id, active);
    setSwitching(false);
    if (!ensureOk(res, notify, active ? "Couldn't resume the watch" : "Couldn't pause the watch")) return;
    setWatch(res.data);
  }

  const details = [
    { label: "Status", value: <StatusDot label={status.label} tone={status.tone} /> },
    {
      label: "Feeds",
      value: (
        <Link href={webRoutes.watchFeeds(watch.id)} className="text-accent hover:underline">
          <CompactCount n={feedCount} />
        </Link>
      ),
    },
    { label: "Steps", value: <CompactCount n={stepCount} /> },
    ...(watch.created_at
      ? [{ label: "Created", value: <LocalTime iso={watch.created_at} format={TIME_FORMAT.DAY} /> }]
      : []),
  ];

  return (
    <WatchContext value={{ watch, summary }}>
      <PageFrame>
        <PageHeader
          parent={{ label: "Watches", href: webRoutes.watches }}
          title={watch.name}
          // The range the counts cover (the server's window for now); the
          // range picker takes this place.
          range={summary && <span className="text-sm text-muted">{windowLabel(summary.window)}</span>}
          actions={
            <Button
              variant="outline"
              size="sm"
              loading={switching}
              onClick={() => void setActive(!watch.is_active)}
              className={HEADER_BUTTON_CLASS}
            >
              {watch.is_active ? "Pause" : "Resume"}
            </Button>
          }
          secondary={[{ label: "Delete", onSelect: () => setDeleting(true), danger: true }]}
        />
        {/* Details comes first in the document, so a narrow screen reads the
            watch's facts before its tabs; from lg it moves to the right column. */}
        <div className="grid gap-x-12 gap-y-8 lg:grid-cols-[minmax(0,1fr)_16rem]">
          <aside aria-labelledby="watch-details" className="lg:col-start-2 lg:row-start-1">
            <h2 id="watch-details" className={TAB_ROW_HEADING}>
              Details
            </h2>
            <DescriptionList items={details} className="grid-cols-2 pt-4 sm:grid-cols-3 lg:grid-cols-1" />
          </aside>
          <div className="min-w-0 lg:col-start-1 lg:row-start-1">
            <Tabs
              label="Watch"
              tabs={[
                { label: "Steps", href: webRoutes.watch(watch.id), count: stepCount },
                { label: "Feeds", href: webRoutes.watchFeeds(watch.id), count: feedCount },
              ]}
            />
            {children}
          </div>
        </div>
      </PageFrame>
      <DeleteWatchDialog watch={watch} open={deleting} onClose={() => setDeleting(false)} />
    </WatchContext>
  );
}
