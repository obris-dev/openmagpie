"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { RESULT, START_PARAM, watchActions, webRoutes } from "@magpie/api-utils";
import type { WatchView } from "@magpie/schema";
import {
  Button,
  CompactCount,
  DescriptionList,
  LocalTime,
  SplitButton,
  StatusDot,
  TIME_FORMAT,
  useNotification,
} from "@magpie/ui";

import { ensureOk } from "@/app/_lib/ensure-ok";
import { FROM_NOW_ON, activeStatus } from "@/app/_lib/status";
import { useOpenOnLoad } from "@/app/_lib/use-open-on-load";
import { useSwapFocus } from "@/app/_lib/use-swap-focus";
import { PageFrame } from "../../_components/page-frame";
import { HEADER_BUTTON_CLASS, PageHeader } from "../../_components/page-header";
import { TAB_ROW_HEADING, Tabs } from "../../_components/tabs";
import { START_EARLIER, START_EARLIER_DESCRIPTION, START_NO_STEPS } from "../_lib/start";
import { WatchContext } from "../_lib/watch-context";
import { DeleteWatchDialog } from "./delete-watch-dialog";
import { StartWatchDialog } from "./start-watch-dialog";
import { useWatchTitle } from "./watch-title";
import { useRange } from "@/app/_lib/use-range";
import { RangeExact, RangePicker } from "../../_components/range-picker";

/** One watch's frame (see DESIGN.md, "Detail"), built like a feed's: the
 * header with its name (renamed in place), Pause / Start and Delete, the Details column, and the Steps /
 * Feeds tabs over the current tab. Kept mounted while the tabs change, and
 * the one holder of the watch: the tabs read it through WatchContext. */
export function WatchShell({
  initialWatch,
  children,
}: {
  initialWatch: WatchView;
  children: ReactNode;
}) {
  const notify = useNotification();
  const [watch, setWatch] = useState(initialWatch);
  // A fresh read (the page re-read after a step changed) replaces the copy.
  const [read, setRead] = useState(initialWatch);
  if (initialWatch !== read) {
    setRead(initialWatch);
    setWatch(initialWatch);
  }
  const [switching, setSwitching] = useState(false);
  // "Start with earlier posts…": open, and a new dialog each time (its
  // amount and checks start fresh).
  const [starting, setStarting] = useState(false);
  const [startKey, setStartKey] = useState(0);
  const [deleting, setDeleting] = useState(false);
  const status = activeStatus(watch.is_active);
  const title = useWatchTitle(watch, setWatch);

  // The range is the Steps tab's (only it shows numbers over one): the
  // picker sits in the header there, and both tabs' links keep it, so going
  // to Feeds and back doesn't lose it.
  const range = useRange().query;
  const pathname = usePathname();
  const onSteps = pathname === webRoutes.watch(watch.id);
  const stepCount = watch.actions?.length ?? 0;
  const feedCount = watch.feeds?.length ?? 0;

  // Start and Pause swap places when the watch turns on or off.
  const {
    onRef: pauseButton,
    offRef: startButton,
    switchTo,
    overlaySwitched,
    afterOverlay,
  } = useSwapFocus(watch.is_active, setWatch);
  // Opened from Activity's guide to start it (`?start=1`): Start is the
  // page's main action until it's clicked, and has the focus.
  const [startAsked, setStartAsked] = useState(false);
  useOpenOnLoad(
    useSearchParams().get(START_PARAM) !== null,
    () => {
      // Already live: nothing to start.
      if (watch.is_active) return;
      setStartAsked(true);
      startButton.current?.focus();
    },
    webRoutes.watch(watch.id, range),
  );

  /** The watch as the server has it now, after a refusal said the page's
   * copy is stale; the focus follows if it turned on or off. */
  async function readAgain() {
    const res = await watchActions.get(watch.id);
    if (res.status !== RESULT.OK) return;
    overlaySwitched();
    switchTo(res.data);
  }

  async function pause() {
    setSwitching(true);
    const res = await watchActions.setActive(watch.id, false);
    setSwitching(false);
    if (!ensureOk(res, notify, "Couldn't pause the watch")) return;
    switchTo(res.data);
  }

  /** Start with new posts from now on. */
  async function start() {
    setStartAsked(false);
    setSwitching(true);
    const res = await watchActions.start(watch.id, null);
    setSwitching(false);
    if (!ensureOk(res, notify, "Couldn't start the watch")) return;
    switchTo(res.data);
  }

  function startEarlier() {
    setStartAsked(false);
    setStartKey((key) => key + 1);
    setStarting(true);
  }

  const details = [
    { label: "Status", value: <StatusDot label={status.label} tone={status.tone} /> },
    {
      label: "Feeds",
      value: (
        <Link href={webRoutes.watchFeeds(watch.id, range)} className="text-accent hover:underline">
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
    <WatchContext value={{ watch, update: setWatch }}>
      <PageFrame>
        <PageHeader
          parent={{ label: "Watches", href: webRoutes.watches }}
          title={title.title}
          titleAction={title.action}
          description={onSteps ? <RangeExact /> : undefined}
          range={onSteps ? <RangePicker /> : undefined}
          actions={
            watch.is_active ? (
              <Button
                ref={pauseButton}
                variant="outline"
                size="sm"
                loading={switching}
                onClick={() => void pause()}
                className={HEADER_BUTTON_CLASS}
              >
                Pause
              </Button>
            ) : (
              // Start is one click, with new posts; the chevron lists every
              // way to start (DESIGN.md, "Split buttons").
              <SplitButton
                ref={startButton}
                menuLabel="More ways to start"
                variant={startAsked ? "primary" : "outline"}
                loading={switching}
                className={HEADER_BUTTON_CLASS}
                items={[
                  { label: "Start", description: FROM_NOW_ON, onSelect: () => void start() },
                  {
                    label: `${START_EARLIER}…`,
                    description: START_EARLIER_DESCRIPTION,
                    onSelect: startEarlier,
                    off: stepCount === 0 ? START_NO_STEPS : undefined,
                  },
                ]}
              />
            )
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
                // Each carries the range, so a tab's path alone says which is open.
                { label: "Steps", href: webRoutes.watch(watch.id, range), count: stepCount, current: onSteps },
                {
                  label: "Feeds",
                  href: webRoutes.watchFeeds(watch.id, range),
                  count: feedCount,
                  current: pathname === webRoutes.watchFeeds(watch.id),
                },
              ]}
            />
            {children}
          </div>
        </div>
      </PageFrame>
      <DeleteWatchDialog watch={watch} open={deleting} onClose={() => setDeleting(false)} />
      <StartWatchDialog
        key={startKey}
        watchId={watch.id}
        open={starting}
        onClose={() => setStarting(false)}
        onStarted={(started) => {
          overlaySwitched();
          switchTo(started);
        }}
        onStale={() => void readAgain()}
        afterLeave={afterOverlay}
      />
    </WatchContext>
  );
}
