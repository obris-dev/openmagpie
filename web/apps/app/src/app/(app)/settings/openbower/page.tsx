import type { Metadata } from "next";
import { cookies } from "next/headers";
import { RESULT } from "@magpie/api-utils";
import { fetchConnectionWithCookie } from "@magpie/api-utils/server";

import { OPENBOWER_AREA, settingsPageTitle } from "../_lib/settings-areas";
import { OpenBowerConnectionPage } from "./_components/openbower-connection-page";
import { OPENBOWER_KIND } from "./_lib/connection-form";

export const metadata: Metadata = { title: settingsPageTitle(OPENBOWER_AREA) };

/** The account's OpenBower connection, read on the server with the session
 * cookie (a lapsed session throws, and the error boundary resumes it). The
 * saved signals read themselves in the browser, so a list that can't load
 * never takes the connection with it. */
export default async function OpenBowerPage() {
  const read = await fetchConnectionWithCookie((await cookies()).toString(), OPENBOWER_KIND);
  if (read.status !== RESULT.OK) throw new Error("OpenBower's connection could not be loaded.");
  return <OpenBowerConnectionPage connection={read.data.items?.[0] ?? null} />;
}
