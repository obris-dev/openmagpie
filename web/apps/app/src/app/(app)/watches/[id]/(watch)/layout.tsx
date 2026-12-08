import type { ReactNode } from "react";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import { RESULT } from "@magpie/api-utils";
import { fetchWatchSummaryWithCookie, fetchWatchWithCookie } from "@magpie/api-utils/server";

import { WatchShell } from "../../_components/watch-shell";

/** One watch's frame, shared by its tabs (Steps, Feeds): the header with
 * Pause / Resume, the Details column, and the tab bar, read once on the
 * server and kept mounted while the tabs change. Only a real 404 is
 * notFound(); a lapsed session throws, and the error boundary resumes it.
 * What its steps did is read alongside; if that read fails, the page shows
 * without the counts rather than failing. */
export default async function WatchLayout({
  params,
  children,
}: {
  params: Promise<{ id: string }>;
  children: ReactNode;
}) {
  const { id } = await params;
  const cookie = (await cookies()).toString();
  const [watch, summary] = await Promise.all([fetchWatchWithCookie(cookie, id), fetchWatchSummaryWithCookie(cookie, id)]);
  if (watch.status === RESULT.MISSING) notFound();
  if (watch.status !== RESULT.OK) throw new Error("This watch could not be loaded.");
  return (
    <WatchShell initialWatch={watch.data} summary={summary.status === RESULT.OK ? summary.data : null}>
      {children}
    </WatchShell>
  );
}
