"use client";

import { createContext, useContext } from "react";
import type { WatchView } from "@magpie/schema";

type WatchState = { watch: WatchView; update: (watch: WatchView) => void };

/** The watch a watch page shows, held once by WatchShell (read by the layout,
 * replaced by any change: Pause / Resume, a rename, its feeds, and a fresh
 * read after a step changes) and read by its tabs, so every part of the page
 * shows the same copy. What its steps did is the Steps tab's own read (it
 * depends on the URL's range). */
export const WatchContext = createContext<WatchState | null>(null);

function useWatchState(): WatchState {
  const state = useContext(WatchContext);
  if (state === null) throw new Error("WatchContext is only available inside WatchShell");
  return state;
}

/** The current watch. Only inside WatchShell (every watch tab is). */
export function useWatch(): WatchView {
  return useWatchState().watch;
}

/** Replace the page's watch with the one a change answered with. */
export function useUpdateWatch(): (watch: WatchView) => void {
  return useWatchState().update;
}
