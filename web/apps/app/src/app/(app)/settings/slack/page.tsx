import type { Metadata } from "next";
import { cookies } from "next/headers";
import { RESULT } from "@magpie/api-utils";
import { fetchConnectionStatusesWithCookie, fetchConnectionsPageWithCookie } from "@magpie/api-utils/server";

import { SLACK_AREA, settingsPageTitle } from "../_lib/settings-areas";
import { SlackConnectionsList } from "./_components/slack-connections-list";
import { SLACK_KIND } from "./_lib/slack-connection-form";

export const metadata: Metadata = { title: settingsPageTitle(SLACK_AREA) };

/** The first page and each connection's status load on the server together,
 * with the session cookie (a lapsed session throws, and the error boundary
 * resumes it). Statuses that couldn't be read show as such, with Retry. */
export default async function SlackConnectionsPage() {
  const cookie = (await cookies()).toString();
  const [page, statuses] = await Promise.all([
    fetchConnectionsPageWithCookie(cookie, SLACK_KIND),
    fetchConnectionStatusesWithCookie(cookie, SLACK_KIND),
  ]);
  if (page.status !== RESULT.OK) throw new Error("Slack connections could not be loaded.");
  return (
    <SlackConnectionsList
      initialPage={page.data}
      initialStatuses={statuses.status === RESULT.OK ? statuses.data : null}
    />
  );
}
