import type { Metadata } from "next";

import { NewFeedForm } from "../_components/new-feed-form";

export const metadata: Metadata = { title: "New feed | OpenMagpie" };

/** Create a feed: its settings and its starting sources, saved together. */
export default function NewFeedPage() {
  return <NewFeedForm />;
}
