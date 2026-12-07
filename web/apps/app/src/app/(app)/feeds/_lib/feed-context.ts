"use client";

import { createContext, useContext } from "react";
import type { FeedView } from "@magpie/schema";

type FeedState = {
  feed: FeedView;
  update: (feed: FeedView) => void;
  /** Bumped whenever the feed's sources change, so a list of them re-reads. */
  sourcesVersion: number;
  /** Open the feed's edit drawer (its settings and sources). */
  edit: () => void;
};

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

/** A number that changes whenever the feed's sources do. */
export function useSourcesVersion(): number {
  return useFeedState().sourcesVersion;
}

/** Replace the page's feed with a newer copy (after a change a tab made). */
export function useUpdateFeed(): (feed: FeedView) => void {
  return useFeedState().update;
}

/** Open the feed's edit drawer, e.g. from an empty state's action. */
export function useEditFeed(): () => void {
  return useFeedState().edit;
}
