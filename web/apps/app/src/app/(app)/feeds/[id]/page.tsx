import type { Metadata } from "next";
import { cookies } from "next/headers";
import { RESULT } from "@magpie/api-utils";
import { fetchFeedItemsWithCookie } from "@magpie/api-utils/server";

import { FeedItems } from "../_components/feed-items";

export const metadata: Metadata = { title: "Feed | OpenMagpie" };

/** The Items tab: what polling produced, newest published first. Reads only
 * its first page: the feed itself (for the retention note) comes from the
 * layout's FeedShell. If the read fails the list offers a retry. */
export default async function FeedItemsPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const items = await fetchFeedItemsWithCookie((await cookies()).toString(), id);
  return <FeedItems initialItems={items.status === RESULT.OK ? items.data : null} />;
}
