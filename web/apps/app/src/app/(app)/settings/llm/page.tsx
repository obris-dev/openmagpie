import type { Metadata } from "next";
import { cookies } from "next/headers";
import { RESULT } from "@magpie/api-utils";
import { fetchConnectionStatusesWithCookie, fetchConnectionsPageWithCookie } from "@magpie/api-utils/server";

import { LLM_AREA, settingsPageTitle } from "../_lib/settings-areas";
import { LlmConnectionsList } from "./_components/llm-connections-list";
import { LLM_KIND } from "./_lib/llm-connection-form";

export const metadata: Metadata = { title: settingsPageTitle(LLM_AREA) };

/** The first page and each connection's status load on the server together,
 * with the session cookie (a lapsed session throws, and the error boundary
 * resumes it). Statuses that couldn't be read show as such, with Retry. */
export default async function LlmConnectionsPage() {
  const cookie = (await cookies()).toString();
  const [page, statuses] = await Promise.all([
    fetchConnectionsPageWithCookie(cookie, LLM_KIND),
    fetchConnectionStatusesWithCookie(cookie, LLM_KIND),
  ]);
  if (page.status !== RESULT.OK) throw new Error("LLM connections could not be loaded.");
  return (
    <LlmConnectionsList
      initialPage={page.data}
      initialStatuses={statuses.status === RESULT.OK ? statuses.data : null}
    />
  );
}
