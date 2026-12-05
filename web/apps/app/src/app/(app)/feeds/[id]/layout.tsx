import type { ReactNode } from "react";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import { RESULT } from "@magpie/api-utils";
import { fetchFeedWithCookie } from "@magpie/api-utils/server";

import { FeedDetailSkeleton } from "../_components/feed-detail-skeleton";
import { FeedShell } from "../_components/feed-shell";

/** One feed's frame, shared by its tabs (Items, Sources): the header with
 * Pause / Resume, the Details column, and the tab bar, read once on the
 * server and kept mounted while the tabs change. Only a real 404 is
 * notFound(); a refused read renders the skeleton while the client guard
 * resumes the session (see the feeds list page). */
export default async function FeedLayout({
  params,
  children,
}: {
  params: Promise<{ id: string }>;
  children: ReactNode;
}) {
  const { id } = await params;
  const feed = await fetchFeedWithCookie((await cookies()).toString(), id);
  if (feed.status === RESULT.MISSING) notFound();
  if (feed.status === RESULT.UNAUTHENTICATED) return <FeedDetailSkeleton />;
  if (feed.status !== RESULT.OK) throw new Error("This feed could not be loaded.");
  return <FeedShell initialFeed={feed.data}>{children}</FeedShell>;
}
