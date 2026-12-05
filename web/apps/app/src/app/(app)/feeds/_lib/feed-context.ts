"use client";

import { createContext, useContext } from "react";
import type { FeedView } from "@magpie/schema";

/** The feed a feed page shows, held once by FeedShell (read by the layout,
 * updated by Pause / Resume) and read by its tabs, so a tab never re-reads it
 * and every part of the page shows the same copy. */
export const FeedContext = createContext<FeedView | null>(null);

/** The current feed. Only inside FeedShell (every feed tab is). */
export function useFeed(): FeedView {
  const feed = useContext(FeedContext);
  if (feed === null) throw new Error("useFeed is only available inside FeedShell");
  return feed;
}
