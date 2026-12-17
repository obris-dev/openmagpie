import type { Metadata } from "next";
import { cookies } from "next/headers";
import { RESULT } from "@magpie/api-utils";
import { fetchWebhooksPageWithCookie } from "@magpie/api-utils/server";

import { WEBHOOKS_AREA, settingsPageTitle } from "../_lib/settings-areas";
import { WebhooksList } from "./_components/webhooks-list";

export const metadata: Metadata = { title: settingsPageTitle(WEBHOOKS_AREA) };

/** The first page loads on the server with the session cookie (a lapsed
 * session throws, and the error boundary resumes it). */
export default async function WebhooksPage() {
  const page = await fetchWebhooksPageWithCookie((await cookies()).toString());
  if (page.status !== RESULT.OK) throw new Error("Webhooks could not be loaded.");
  return <WebhooksList initialPage={page.data} />;
}
