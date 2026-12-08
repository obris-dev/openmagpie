import type { Metadata } from "next";

import { WatchFeeds } from "../../../_components/watch-feeds";

export const metadata: Metadata = { title: "Feeds | OpenMagpie" };

/** The Feeds tab: the feeds the watch reads. They come with the watch (from
 * the layout's WatchShell), so this tab reads nothing itself. */
export default function WatchFeedsPage() {
  return <WatchFeeds />;
}
