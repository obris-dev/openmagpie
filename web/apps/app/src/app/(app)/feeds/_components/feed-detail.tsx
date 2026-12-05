"use client";

import { useState } from "react";
import { feedActions, webRoutes } from "@magpie/api-utils";
import type { FeedItemListResponse, FeedView } from "@magpie/schema";
import { Button, RelativeTime, useNotification } from "@magpie/ui";

import { ensureOk } from "@/app/_lib/ensure-ok";
import { Breadcrumbs } from "../../_components/breadcrumbs";
import { StatusPill } from "../../_components/status-pill";
import { formatInterval } from "../_lib/format";
import { feedStatus } from "../_lib/status";
import { FeedItems } from "./feed-items";
import { FeedSources } from "./feed-sources";
import { FeedsPageFrame } from "./feeds-page-frame";

/** One feed: its polling state (with Pause / Resume), its sources, and the
 * items polling produced. */
export function FeedDetail({
  initialFeed,
  initialItems,
}: {
  initialFeed: FeedView;
  initialItems: FeedItemListResponse | null;
}) {
  const notify = useNotification();
  const [feed, setFeed] = useState(initialFeed);
  const [switching, setSwitching] = useState(false);
  const status = feedStatus(feed.is_active);

  async function setActive(active: boolean) {
    setSwitching(true);
    const res = await feedActions.setActive(feed.id, active);
    setSwitching(false);
    if (!ensureOk(res, notify, active ? "Couldn't resume the feed" : "Couldn't pause the feed")) return;
    setFeed(res.data);
  }

  return (
    <FeedsPageFrame>
      <header className="space-y-2">
        <Breadcrumbs trail={[{ label: "Feeds", href: webRoutes.feeds }]} />
        <div className="flex items-start gap-3">
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <h1 className="truncate text-2xl font-bold text-foreground">{feed.name}</h1>
            <StatusPill label={status.label} tone={status.tone} />
          </div>
          <Button variant="outline" size="sm" loading={switching} onClick={() => void setActive(!feed.is_active)}>
            {feed.is_active ? "Pause" : "Resume"}
          </Button>
        </div>
        <ul className="flex flex-wrap gap-x-3 gap-y-1 text-sm text-muted">
          <li>Polls every {formatInterval(feed.poll_interval_seconds)}</li>
          <li aria-hidden>|</li>
          <li>
            {feed.last_polled_at ? (
              <>
                Last polled <RelativeTime iso={feed.last_polled_at} />
              </>
            ) : (
              "Not polled yet"
            )}
          </li>
          {feed.is_active && feed.next_poll_at && (
            <>
              <li aria-hidden>|</li>
              <li>
                Next poll <RelativeTime iso={feed.next_poll_at} />
              </li>
            </>
          )}
          {feed.data?.retention_days !== undefined && (
            <>
              <li aria-hidden>|</li>
              <li>Keeps items {feed.data.retention_days} days</li>
            </>
          )}
        </ul>
      </header>
      <FeedSources feedId={feed.id} sources={feed.sources ?? []} />
      <FeedItems feedId={feed.id} initialItems={initialItems} />
    </FeedsPageFrame>
  );
}
