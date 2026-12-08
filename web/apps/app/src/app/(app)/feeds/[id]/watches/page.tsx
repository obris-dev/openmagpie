import type { Metadata } from "next";
import { cookies } from "next/headers";
import { RESULT } from "@magpie/api-utils";
import { fetchFeedWatchesWithCookie } from "@magpie/api-utils/server";

import { FeedWatches } from "../../_components/feed-watches";

export const metadata: Metadata = { title: "Watches | OpenMagpie" };

/** The Watches tab: the watches that read this feed, newest first, a page at
 * a time. Reads only its first page: the total comes from the layout's
 * FeedShell. If the read fails the list offers a retry. */
export default async function FeedWatchesPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const watches = await fetchFeedWatchesWithCookie((await cookies()).toString(), id);
  return <FeedWatches initialWatches={watches.status === RESULT.OK ? watches.data : null} />;
}
