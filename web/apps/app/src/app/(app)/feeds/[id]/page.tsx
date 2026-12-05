import type { Metadata } from "next";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import { RESULT } from "@magpie/api-utils";
import { fetchFeedItemsWithCookie, fetchFeedWithCookie } from "@magpie/api-utils/server";

import { FeedDetail } from "../_components/feed-detail";
import { FeedDetailSkeleton } from "../_components/feed-detail-skeleton";

export const metadata: Metadata = { title: "Feed | OpenMagpie" };

/** One feed: its config and sources, plus the first page of items, both read
 * on the server. Only a real 404 is notFound(); a down API reaches the error
 * boundary. A refused read renders the skeleton while the client guard
 * resumes the session (see the feeds list page). */
export default async function FeedPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const cookieHeader = (await cookies()).toString();
  const [feed, items] = await Promise.all([
    fetchFeedWithCookie(cookieHeader, id),
    fetchFeedItemsWithCookie(cookieHeader, id),
  ]);
  if (feed.status === RESULT.MISSING) notFound();
  if (feed.status === RESULT.UNAUTHENTICATED) return <FeedDetailSkeleton />;
  if (feed.status !== RESULT.OK) throw new Error("This feed could not be loaded.");
  // The items read is secondary: if it failed, the page still renders and the
  // items section offers a retry.
  const firstItems = items.status === RESULT.OK ? items.data : null;
  return <FeedDetail initialFeed={feed.data} initialItems={firstItems} />;
}
