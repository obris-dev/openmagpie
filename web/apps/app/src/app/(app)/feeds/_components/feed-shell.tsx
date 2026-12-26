"use client";

import { useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { RESULT, feedActions, webRoutes } from "@magpie/api-utils";
import type { FeedView } from "@magpie/schema";
import {
  Button,
  CompactCount,
  DescriptionList,
  LocalTime,
  RelativeTime,
  SplitButton,
  StatusDot,
  TIME_FORMAT,
  useNotification,
} from "@magpie/ui";

import { ensureOk } from "@/app/_lib/ensure-ok";
import { formatInterval } from "@/app/_lib/interval";
import { activeStatus } from "@/app/_lib/status";
import { useDrawer } from "@/app/_lib/use-drawer";
import { useSwapFocus } from "@/app/_lib/use-swap-focus";
import { PageFrame } from "../../_components/page-frame";
import { HEADER_BUTTON_CLASS, PageHeader } from "../../_components/page-header";
import { TAB_ROW_HEADING, Tabs } from "../../_components/tabs";
import { FeedContext } from "../_lib/feed-context";
import { DEFAULT_RETENTION_DAYS } from "../_lib/feed-form";
import { DeleteFeedDialog } from "./delete-feed-dialog";
import { FeedDrawer } from "./feed-drawer";
import { RESYNC_LABEL, RESYNC_NO_SOURCES, allSourcesDisplay } from "../_lib/resync";
import { SeekDrawer } from "./seek-drawer";

/** One feed's frame (see DESIGN.md, "Detail"): the header with Pause /
 * Resume, the Details column, and the Items / Sources / Watches tabs over the current
 * tab's list. Kept mounted while the tabs change, and the one holder of the
 * feed: the tabs read it through FeedContext (useFeed) instead of reading it
 * again, so Pause / Resume, an edit, and source changes reach every part. */
export function FeedShell({ initialFeed, children }: { initialFeed: FeedView; children: ReactNode }) {
  const router = useRouter();
  const notify = useNotification();
  const [feed, setFeed] = useState(initialFeed);
  const [switching, setSwitching] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const editor = useDrawer();
  const resyncer = useDrawer();
  // Which resync the drawer is for, fixed as it opens: it stays the same
  // while it closes, though the feed it resumed is running by then.
  const [resyncResumes, setResyncResumes] = useState(false);
  const [sourcesVersion, setSourcesVersion] = useState(0);
  const status = activeStatus(feed.is_active);
  const sourceCount = feed.source_count;

  // Pause and Resume swap places when the feed turns on or off.
  const { onRef: pauseButton, offRef: resumeButton, switchTo, refocus } = useSwapFocus(feed.is_active, setFeed);
  // Set when the drawer resumed the feed: once it has closed, the focus goes
  // to Pause rather than back to the menu that opened it (gone by then).
  const resumedHere = useRef(false);

  function openResync(resumes: boolean) {
    setResyncResumes(resumes);
    resyncer.show();
  }

  // A resume and resync answers with the resync's tally, so the feed is read
  // again for what the resume changed (its next poll).
  async function resumed() {
    const res = await feedActions.get(feed.id);
    switchTo(res.status === RESULT.OK ? res.data : (shown: FeedView) => ({ ...shown, is_active: true }));
  }

  async function setActive(active: boolean) {
    setSwitching(true);
    const res = await feedActions.setActive(feed.id, active);
    setSwitching(false);
    if (!ensureOk(res, notify, active ? "Couldn't resume the feed" : "Couldn't pause the feed")) return;
    switchTo(res.data);
  }

  const details = [
    { label: "Status", value: <StatusDot label={status.label} tone={status.tone} /> },
    {
      label: "Sources",
      value: (
        <Link href={webRoutes.feedSources(feed.id)} className="text-accent hover:underline">
          <CompactCount n={sourceCount} />
        </Link>
      ),
    },
    {
      label: "Watches",
      value: (
        <Link href={webRoutes.feedWatches(feed.id)} className="text-accent hover:underline">
          <CompactCount n={feed.watch_count} />
        </Link>
      ),
    },
    { label: "Polls every", value: formatInterval(feed.poll_interval_seconds) },
    {
      label: "Last polled",
      value: feed.last_polled_at ? <RelativeTime iso={feed.last_polled_at} /> : "Not yet",
    },
    ...(feed.is_active && feed.next_poll_at ? [{ label: "Next poll", value: <RelativeTime iso={feed.next_poll_at} pastLabel="Due now" /> }] : []),
    ...(feed.data?.retention_days !== undefined
      ? [{ label: "Keeps items for", value: `${feed.data.retention_days} days` }]
      : []),
    ...(feed.created_at ? [{ label: "Created", value: <LocalTime iso={feed.created_at} format={TIME_FORMAT.DAY} /> }] : []),
  ];

  return (
    <FeedContext value={{ feed, update: setFeed, sourcesVersion, edit: editor.show }}>
      <PageFrame>
        <PageHeader
          parent={{ label: "Feeds", href: webRoutes.feeds }}
          title={feed.name}
          actions={
            feed.is_active ? (
              <Button
                ref={pauseButton}
                variant="outline"
                size="sm"
                loading={switching}
                onClick={() => void setActive(false)}
                className={HEADER_BUTTON_CLASS}
              >
                Pause
              </Button>
            ) : (
              // Resume is one click, from now; the chevron also resumes and
              // resyncs in one step (a separate resume starts every source
              // from now; DESIGN.md, "Split buttons").
              <SplitButton
                ref={resumeButton}
                menuLabel="More ways to resume"
                loading={switching}
                className={HEADER_BUTTON_CLASS}
                items={[
                  { label: "Resume", description: "With new posts from now on", onSelect: () => void setActive(true) },
                  {
                    label: RESYNC_LABEL.RESUME_AND_RESYNC,
                    description: "Also collect the posts it missed since a time you pick",
                    onSelect: () => openResync(true),
                    off: sourceCount === 0 ? RESYNC_NO_SOURCES : undefined,
                  },
                ]}
              />
            )
          }
          secondary={[
            { label: "Edit", onSelect: editor.show, shown: true },
            // A running feed's resync; a paused one's is in Resume's menu.
            ...(feed.is_active
              ? [
                  {
                    label: RESYNC_LABEL.RESYNC,
                    onSelect: () => openResync(false),
                    off: sourceCount === 0 ? RESYNC_NO_SOURCES : undefined,
                  },
                ]
              : []),
            { label: "Delete", onSelect: () => setDeleting(true), danger: true },
          ]}
        />
        {/* Details comes first in the document, so a narrow screen reads the
            feed's facts before its lists; from lg it moves to the right column. */}
        <div className="grid gap-x-12 gap-y-8 lg:grid-cols-[minmax(0,1fr)_16rem]">
          <aside aria-labelledby="feed-details" className="lg:col-start-2 lg:row-start-1">
            <h2 id="feed-details" className={TAB_ROW_HEADING}>
              Details
            </h2>
            <DescriptionList items={details} className="grid-cols-2 pt-4 sm:grid-cols-3 lg:grid-cols-1" />
          </aside>
          <div className="min-w-0 lg:col-start-1 lg:row-start-1">
            <Tabs
              label="Feed"
              tabs={[
                { label: "Items", href: webRoutes.feed(feed.id) },
                { label: "Sources", href: webRoutes.feedSources(feed.id), count: sourceCount },
                { label: "Watches", href: webRoutes.feedWatches(feed.id), count: feed.watch_count },
              ]}
            />
            {children}
          </div>
        </div>
      </PageFrame>
      {editor.mounted && (
        <FeedDrawer
          key={editor.key}
          feed={feed}
          open={editor.open}
          onClose={editor.close}
          afterLeave={editor.afterLeave}
          onSaved={(saved) => {
            setFeed(saved);
            setSourcesVersion((version) => version + 1);
          }}
          onGone={() => router.replace(webRoutes.feeds)}
        />
      )}
      {resyncer.mounted && (
        <SeekDrawer
          key={resyncer.key}
          target={{ feedId: feed.id, display: allSourcesDisplay(sourceCount) }}
          retentionDays={feed.data?.retention_days ?? DEFAULT_RETENTION_DAYS}
          open={resyncer.open}
          onClose={resyncer.close}
          afterLeave={() => {
            resyncer.afterLeave();
            if (!resumedHere.current) return;
            resumedHere.current = false;
            refocus();
          }}
          resume={resyncResumes}
          onResumed={() => {
            resumedHere.current = true;
            void resumed();
          }}
        />
      )}
      <DeleteFeedDialog
        feed={feed}
        open={deleting}
        onClose={() => setDeleting(false)}
        onCount={(count) => setFeed((shown) => ({ ...shown, watch_count: count }))}
      />
    </FeedContext>
  );
}
