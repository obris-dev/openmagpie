import type { Metadata } from "next";
import { cookies } from "next/headers";
import { RESULT } from "@magpie/api-utils";
import { fetchFeedSourcesWithCookie } from "@magpie/api-utils/server";

import { FeedSourcesList } from "../../_components/feed-sources-list";

export const metadata: Metadata = { title: "Sources | OpenMagpie" };

/** The Sources tab: where the feed polls, in configured order, a page at a
 * time. Reads only its first page: the total its footer counts against comes
 * from the layout's FeedShell. */
export default async function FeedSourcesPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const sources = await fetchFeedSourcesWithCookie((await cookies()).toString(), id);
  return <FeedSourcesList initialSources={sources.status === RESULT.OK ? sources.data : null} />;
}
