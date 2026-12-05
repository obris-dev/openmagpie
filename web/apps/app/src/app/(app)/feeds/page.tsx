import type { Metadata } from "next";
import { cookies } from "next/headers";
import { RESULT } from "@magpie/api-utils";
import { fetchFeedsPageWithCookie } from "@magpie/api-utils/server";

import { FeedsList } from "./_components/feeds-list";
import { FeedsListSkeleton } from "./_components/feeds-list-skeleton";

export const metadata: Metadata = { title: "Feeds | OpenMagpie" };

/** The first page loads on the server with the session cookie. A refused
 * read renders the skeleton, not a login redirect: the access cookie may
 * just have lapsed, and the layout's client guard resumes the session (then
 * re-renders this page with it) or sends the user to login itself. */
export default async function FeedsPage() {
  const page = await fetchFeedsPageWithCookie((await cookies()).toString());
  if (page.status === RESULT.UNAUTHENTICATED) return <FeedsListSkeleton />;
  if (page.status !== RESULT.OK) throw new Error("Feeds could not be loaded.");
  return <FeedsList initialFeeds={page.data.items ?? []} initialNextCursor={page.data.next_cursor} />;
}
