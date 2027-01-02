import type { Metadata } from "next";
import { cookies } from "next/headers";
import { notFound } from "next/navigation";
import { RESULT } from "@magpie/api-utils";
import { fetchConnectionStatusesWithCookie, fetchConnectionsPageWithCookie } from "@magpie/api-utils/server";
import { CONNECTION_KIND_FACTS } from "@magpie/schema";

import { isListedConnectionKind } from "@/app/_lib/connection-kinds";
import { ConnectionsList } from "../_components/connections-list";
import { connectionArea, settingsPageTitle } from "../_lib/settings-areas";

type Props = { params: Promise<{ kind: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { kind } = await params;
  return isListedConnectionKind(kind) ? { title: settingsPageTitle(connectionArea(kind)) } : {};
}

/** A connection kind's Settings page (`/settings/llm`, `/settings/slack`); a
 * kind with no page is not found. The first page and each connection's status
 * load on the server together, with the session cookie (a lapsed session
 * throws, and the error boundary resumes it). Statuses that couldn't be read
 * show as such, with Retry. */
export default async function ConnectionsPage({ params }: Props) {
  const { kind } = await params;
  if (!isListedConnectionKind(kind)) notFound();
  const cookie = (await cookies()).toString();
  const [page, statuses] = await Promise.all([
    fetchConnectionsPageWithCookie(cookie, kind),
    fetchConnectionStatusesWithCookie(cookie, kind),
  ]);
  if (page.status !== RESULT.OK) {
    throw new Error(`${CONNECTION_KIND_FACTS[kind].label} connections could not be loaded.`);
  }
  return (
    <ConnectionsList
      key={kind}
      kind={kind}
      initialPage={page.data}
      initialStatuses={statuses.status === RESULT.OK ? statuses.data : null}
    />
  );
}
