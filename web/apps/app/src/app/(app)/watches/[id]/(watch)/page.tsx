import type { Metadata } from "next";
import { cookies } from "next/headers";
import { RESULT } from "@magpie/api-utils";
import { fetchWatchSummaryWithCookie } from "@magpie/api-utils/server";

import { WatchSteps } from "../../_components/watch-steps";
import { rangeOf, searchReader } from "../../_lib/range";

export const metadata: Metadata = { title: "Watch | OpenMagpie" };

/** The Steps tab: what the watch does with each post, in order, and what
 * each step did over the range the URL asks for (`since` / `until`, the range
 * picker's; none is the last 7 days). The watch comes from the layout's
 * WatchShell; a failed summary read leaves the steps without counts. */
export default async function WatchStepsPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { id } = await params;
  const asked = rangeOf(searchReader(await searchParams));
  const cookie = (await cookies()).toString();
  const summary = await fetchWatchSummaryWithCookie(cookie, id, asked);
  return <WatchSteps summary={summary.status === RESULT.OK ? summary.data : null} />;
}
