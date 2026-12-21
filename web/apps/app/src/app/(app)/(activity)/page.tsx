import type { Metadata } from "next";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import { RESULT, type ActivityList } from "@magpie/api-utils";
import { fetchActivityPageWithCookie, fetchActivitySummaryWithCookie } from "@magpie/api-utils/server";

import { RANGE_PRESET, rangeOf, searchReader } from "@/app/_lib/range";
import { ActivityPage } from "./_components/activity-page";
import { FIRST_LIST, isActivityList } from "./_lib/activity-rows";

export const metadata: Metadata = { title: "Activity | OpenMagpie" };

type Param = string | string[] | undefined;

/** Activity across the account's watches: a list per outcome (`?outcome=`,
 * none is Delivered) over the range the URL asks for (`since` / `until`),
 * narrowed to one watch (`?watch=`). The counts come from one summary read
 * (the account's, so the watch filter can list every watch with something
 * in the range; one watch's counts are its share), and the list reads the
 * summary's resolved range, so a tab lists exactly what its count counts.
 * An unknown list is a 404, as is a watch that isn't the account's; a failed
 * list read leaves the list with a retry, a failed summary read the tabs
 * without counts. */
export default async function ActivityRoute({
  searchParams,
}: {
  searchParams: Promise<{ outcome?: Param; since?: Param; until?: Param; watch?: Param }>;
}) {
  const { outcome, since, until, watch } = await searchParams;
  if (Array.isArray(outcome) || Array.isArray(watch)) notFound();
  const list: ActivityList = outcome ? (isActivityList(outcome) ? outcome : notFound()) : FIRST_LIST;
  const watchId = watch || undefined;
  const asked = rangeOf(searchReader({ since, until }));
  const cookie = (await cookies()).toString();
  const summary = await fetchActivitySummaryWithCookie(cookie, asked);
  // The summary's whole range, resolved by the server. Unread, the range as
  // asked, else the default.
  const range =
    summary.status === RESULT.OK
      ? { since: summary.data.since, until: summary.data.until ?? undefined }
      : { since: asked.since ?? RANGE_PRESET.LAST_7_DAYS, until: asked.until };
  const [page, quiet] = await Promise.all([
    fetchActivityPageWithCookie(cookie, list, { ...range, watch: watchId }),
    // The asked watch by name when it has nothing in the range (the
    // account's summary lists only watches with something): its own share.
    watchId && summary.status === RESULT.OK && !summary.data.watches?.some((w) => w.id === watchId)
      ? fetchActivitySummaryWithCookie(cookie, { ...asked, watch: watchId })
      : null,
  ]);
  if (page.status === RESULT.MISSING || quiet?.status === RESULT.MISSING) notFound();
  const askedWatch = quiet?.status === RESULT.OK ? (quiet.data.watches?.[0] ?? null) : null;
  return (
    <ActivityPage
      list={list}
      watchId={watchId}
      askedWatch={askedWatch}
      summary={summary.status === RESULT.OK ? summary.data : null}
      range={range}
      initialPage={page.status === RESULT.OK ? page.data : null}
    />
  );
}
