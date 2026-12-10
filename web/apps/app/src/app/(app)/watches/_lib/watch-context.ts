"use client";

import { createContext, useContext } from "react";
import type { WatchView } from "@magpie/schema";

type WatchState = { watch: WatchView };

/** The watch a watch page shows, held once by WatchShell (read by the layout,
 * replaced by any change: Pause / Resume) and read by its tabs, so a tab
 * never re-reads it and every part of the page shows the same copy. What its
 * steps did is the Steps tab's own read (it depends on the URL's range). */
export const WatchContext = createContext<WatchState | null>(null);

/** The current watch. Only inside WatchShell (every watch tab is). */
export function useWatch(): WatchView {
  const state = useContext(WatchContext);
  if (state === null) throw new Error("WatchContext is only available inside WatchShell");
  return state.watch;
}
