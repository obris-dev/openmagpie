import type { Metadata } from "next";
import { cookies } from "next/headers";
import { RESULT } from "@magpie/api-utils";
import { fetchWatchesPageWithCookie } from "@magpie/api-utils/server";

import { WatchesList } from "./_components/watches-list";

export const metadata: Metadata = { title: "Watches | OpenMagpie" };

/** The first page loads on the server with the session cookie (a lapsed
 * session throws, and the error boundary resumes it). */
export default async function WatchesPage() {
  const page = await fetchWatchesPageWithCookie((await cookies()).toString());
  if (page.status !== RESULT.OK) throw new Error("Watches could not be loaded.");
  return <WatchesList initialPage={page.data} />;
}
