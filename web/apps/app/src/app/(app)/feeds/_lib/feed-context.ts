"use client";

import { createContext, useContext } from "react";
import type { FeedView } from "@magpie/schema";

type FeedState = { feed: FeedView; update: (feed: FeedView) => void };

/** The feed a feed page shows, held once by FeedShell (read by the layout,
 * replaced by any change: Pause / Resume, an edit, sources added or removed)
 * and read by its tabs, so a tab never re-reads it and every part of the page
 * shows the same copy. */
export const FeedContext = createContext<FeedState | null>(null);

function useFeedState(): FeedState {
  const state = useContext(FeedContext);
  if (state === null) throw new Error("useFeed is only available inside FeedShell");
  return state;
}

/** The current feed. Only inside FeedShell (every feed tab is). */
export function useFeed(): FeedView {
  return useFeedState().feed;
}

/** Replace the page's feed with a newer copy (after a change a tab made). */
export function useUpdateFeed(): (feed: FeedView) => void {
  return useFeedState().update;
}
