"use client";

import { useSyncExternalStore } from "react";

import { TIME_FORMAT, formatMoment, formatRelative, type TimeFormat } from "./local-time-format";

const neverChanges = () => () => {};

/** A moment in the reader's own time zone. The server cannot know that
 * zone, so the server render (and the hydration that must match it)
 * reads in UTC, named so, and the browser renders the local reading
 * straight after: a hand-written local format would disagree between
 * the two, which is a hydration error. */
export function LocalTime({
  iso,
  format,
  className,
  title,
}: {
  iso: string;
  format: TimeFormat;
  className?: string;
  /** What a hover shows, such as the stored value behind the reading. */
  title?: string;
}) {
  const hydrated = useSyncExternalStore(
    neverChanges,
    () => true,
    () => false,
  );
  const text = formatMoment(iso, format, hydrated ? undefined : "UTC");
  return (
    <time dateTime={iso} className={className} title={title}>
      {text}
    </time>
  );
}

// One clock for every RelativeTime on the page: a tick a minute, so "3m ago"
// stays true without each instance running its own timer.
const MINUTE_MS = 60_000;
const listeners = new Set<() => void>();
let timer: ReturnType<typeof setInterval> | undefined;

function subscribeMinute(onTick: () => void): () => void {
  listeners.add(onTick);
  timer ??= setInterval(() => listeners.forEach((listener) => listener()), MINUTE_MS);
  return () => {
    listeners.delete(onTick);
    if (listeners.size === 0 && timer !== undefined) {
      clearInterval(timer);
      timer = undefined;
    }
  };
}

const currentMinute = () => Math.floor(Date.now() / MINUTE_MS);
const noMinuteOnServer = () => null;

/** How long ago (or until) a moment is: "3m ago", "in 2m". The server can't
 * know when the page will be read, so the server render (and the hydration
 * that matches it) shows the UTC stamp, and the browser swaps in the relative
 * reading, refreshed each minute. Hover shows the full local time. */
export function RelativeTime({ iso, className }: { iso: string; className?: string }) {
  const minute = useSyncExternalStore(subscribeMinute, currentMinute, noMinuteOnServer);
  const exact = formatMoment(iso, TIME_FORMAT.STAMP, minute === null ? "UTC" : undefined);
  // "Now" is the clock's minute (the store's snapshot), not a fresh
  // Date.now(): render stays pure, and the reading moves once a minute.
  const text = minute === null ? exact : formatRelative(iso, minute * MINUTE_MS);
  return (
    <time dateTime={iso} className={className} title={exact}>
      {text}
    </time>
  );
}
