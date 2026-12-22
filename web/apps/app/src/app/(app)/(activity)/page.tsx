import type { Metadata } from "next";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import { RESULT, type ActivityList } from "@magpie/api-utils";
import {
  fetchActivityPageWithCookie,
  fetchActivitySummaryWithCookie,
  fetchWatchesPageWithCookie,
} from "@magpie/api-utils/server";

import { RANGE_PRESET, rangeOf, searchReader } from "@/app/_lib/range";
import { ActivityGuidePage, ActivityPage } from "./_components/activity-page";
import { guideSteps } from "./_lib/activity-guide";
import { FIRST_LIST, isActivityList } from "./_lib/activity-rows";

export const metadata: Metadata = { title: "Activity | OpenMagpie" };

type Param = string | string[] | undefined;

/** Activity across the account's watches: a list per stage (`?stage=`,
 * none is Delivered) over the range the URL asks for (`since` / `until`),
 * narrowed to one watch (`?watch=`). The counts come from one summary read
 * (the account's, so By watch can list every watch with something in the
 * range; narrowed, the watch's own row), and the list reads the summary's
 * resolved range, so a tab lists exactly what its count counts. A watch the
 * account's summary doesn't list (nothing in the range) is read on its own,
 * over the same resolved range, for its name.
 * Until the account's first activity, the page is the first-run guide
 * instead (no list read). The account's watches (first page) are read only
 * when something needs one: the guide's buttons, or an empty list's button
 * for a step no watch has.
 * An unknown list is a 404, as is a watch that isn't the account's; a failed
 * list read leaves the list with a retry, a failed summary read the tabs
 * without counts. */
export default async function ActivityRoute({
  searchParams,
}: {
  searchParams: Promise<{ stage?: Param; since?: Param; until?: Param; watch?: Param }>;
}) {
  const { stage, since, until, watch } = await searchParams;
  if (Array.isArray(stage) || Array.isArray(watch)) notFound();
  const list: ActivityList = stage ? (isActivityList(stage) ? stage : notFound()) : FIRST_LIST;
  const watchId = watch || undefined;
  const asked = rangeOf(searchReader({ since, until }));
  const cookie = (await cookies()).toString();
  const summary = await fetchActivitySummaryWithCookie(cookie, asked);
  const setup = summary.status === RESULT.OK ? (summary.data.setup ?? null) : null;
  // Started now, awaited with the list's reads (never before them). The
  // guide needs it only once there's a watch; an empty list's button, while
  // a filter or a delivery step is missing.
  const watchesRead =
    setup && (setup.activity ? !setup.delivery_step || !setup.filter_step : setup.watch)
      ? fetchWatchesPageWithCookie(cookie)
      : null;
  if (setup && !setup.activity) {
    const [watches, narrowed] = await Promise.all([
      readWatches(watchesRead),
      // Narrowed to a watch: still a 404 when it isn't the account's.
      watchId ? fetchActivitySummaryWithCookie(cookie, { ...asked, watch: watchId }) : null,
    ]);
    if (narrowed?.status === RESULT.MISSING) notFound();
    return <ActivityGuidePage steps={guideSteps(setup, watches)} />;
  }
  // The summary's whole range, resolved by the server. Unread, the range as
  // asked, else the default.
  const range =
    summary.status === RESULT.OK
      ? { since: summary.data.since, until: summary.data.until ?? undefined }
      : { since: asked.since ?? RANGE_PRESET.LAST_7_DAYS, until: asked.until };
  const listed = summary.status === RESULT.OK ? summary.data.watches?.find((w) => w.id === watchId) : undefined;
  const [page, narrowed, watches] = await Promise.all([
    fetchActivityPageWithCookie(cookie, list, { ...range, watch: watchId }),
    // Narrowed to a watch the account's summary doesn't list: its own read,
    // for its name (and a 404 for a watch that isn't the account's).
    watchId && !listed ? fetchActivitySummaryWithCookie(cookie, { ...range, watch: watchId }) : null,
    readWatches(watchesRead),
  ]);
  if (page.status === RESULT.MISSING || narrowed?.status === RESULT.MISSING) notFound();
  const watchRow = listed ?? (narrowed?.status === RESULT.OK ? narrowed.data.watches?.[0] : undefined);
  return (
    <ActivityPage
      setup={setup}
      addable={watches.items}
      list={list}
      watchId={watchId}
      watchRow={watchRow ?? null}
      summary={summary.status === RESULT.OK ? summary.data : null}
      range={range}
      initialPage={page.status === RESULT.OK ? page.data : null}
    />
  );
}

/** The account's watches as the guide and an empty list's button take them:
 * the first page and whether there's more; none when unread. */
async function readWatches(read: ReturnType<typeof fetchWatchesPageWithCookie> | null) {
  const res = read ? await read : null;
  if (res?.status !== RESULT.OK) return { items: [], more: false };
  return {
    items: (res.data.items ?? []).map(({ id, name }) => ({ id, name })),
    more: res.data.next_cursor != null,
  };
}
