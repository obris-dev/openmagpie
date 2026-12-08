import type { Metadata } from "next";

import { WatchSteps } from "../../_components/watch-steps";

export const metadata: Metadata = { title: "Watch | OpenMagpie" };

/** The Steps tab: what the watch does with each post, in order. The watch
 * itself comes from the layout's WatchShell. */
export default function WatchStepsPage() {
  return <WatchSteps />;
}
