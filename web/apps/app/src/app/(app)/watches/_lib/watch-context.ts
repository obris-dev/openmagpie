"use client";

import { createContext, useContext } from "react";
import type { WatchRunSummary, WatchView } from "@magpie/schema";

/** The watch, and what its steps did (null when that read failed: the page
 * shows without the counts). */
type WatchState = { watch: WatchView; summary: WatchRunSummary | null };

/** The watch a watch page shows, held once by WatchShell (read by the layout,
 * replaced by any change: Pause / Resume) and read by its tabs, so a tab
 * never re-reads it and every part of the page shows the same copy. */
export const WatchContext = createContext<WatchState | null>(null);

/** The current watch. Only inside WatchShell (every watch tab is). */
export function useWatch(): WatchView {
  return useWatchState().watch;
}

/** What the watch's steps did in the last 7 days, or null when it couldn't
 * be read. */
export function useWatchSummary(): WatchRunSummary | null {
  return useWatchState().summary;
}

function useWatchState(): WatchState {
  const state = useContext(WatchContext);
  if (state === null) throw new Error("WatchContext is only available inside WatchShell");
  return state;
}
