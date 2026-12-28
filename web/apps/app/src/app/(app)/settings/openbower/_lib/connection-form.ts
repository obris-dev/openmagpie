import { RESULT, fieldErrors, isGone, type ApiResult } from "@magpie/api-utils";
import { ConnectionKindSchema, type ConnectionWire } from "@magpie/schema";

import { newCheck, splitRefusalBy, type FormCheck } from "@/app/_lib/form-check";
import { MASKED } from "@/app/_lib/masked";
import { shownHost } from "@/app/_lib/webhook-target";

/** This page's kind of connection, as the contract names it. */
export const OPENBOWER_KIND = ConnectionKindSchema.enum.openbower;

/** The OpenBower connection's settings, by the names the server files a
 * refusal under (a 400's keys, a check's `field`). */
export const OPENBOWER_FIELD = { SERVER: "server_url", KEY: "api_key" } as const;

export type ConnectionFormValues = { serverUrl: string; apiKey: string };

export function connectionFormOf(connection: ConnectionWire | null): ConnectionFormValues {
  const settings = connection?.settings ?? {};
  return {
    serverUrl: typeof settings[OPENBOWER_FIELD.SERVER] === "string" ? settings[OPENBOWER_FIELD.SERVER] : "",
    apiKey: connection ? MASKED : "",
  };
}

/** The settings a save or a check sends: the key as typed, or masked to keep
 * the saved one (the server refuses that for another server). */
export function connectionSettingsOf(values: ConnectionFormValues) {
  return { [OPENBOWER_FIELD.SERVER]: values.serverUrl.trim(), [OPENBOWER_FIELD.KEY]: values.apiKey.trim() };
}

/** The connection's host, as the status line names it ("openbower.example.com"). */
export function connectionHost(connection: ConnectionWire): string {
  const server = connection.settings?.[OPENBOWER_FIELD.SERVER];
  return typeof server === "string" ? shownHost(server) : "";
}

/** What Save (and Check the key) need first: both boxes filled. */
export function checkConnectionForm(values: ConnectionFormValues): FormCheck {
  const check = newCheck();
  if (!values.serverUrl.trim()) check.required.push(OPENBOWER_FIELD.SERVER);
  if (!values.apiKey.trim()) check.required.push(OPENBOWER_FIELD.KEY);
  return check;
}

/** The settings an edit changed, so their messages clear (`withoutEdited`). */
export function editedConnectionFields(before: ConnectionFormValues, after: ConnectionFormValues): string[] {
  return [
    ...(after.serverUrl !== before.serverUrl ? [OPENBOWER_FIELD.SERVER] : []),
    ...(after.apiKey !== before.apiKey ? [OPENBOWER_FIELD.KEY] : []),
  ];
}

const SHOWN: readonly string[] = Object.values(OPENBOWER_FIELD);

/** A refusal split for the drawer: each setting's message under its box,
 * anything else (changed meanwhile, a throttle) in the footer. */
export function splitConnectionRefusal(fields: Record<string, string>, message: string) {
  return splitRefusalBy(fields, message, (key) => SHOWN.includes(key));
}

/** Why a save or a check found the page out of date: the connection it was
 * about is gone (disconnected in another tab or the CLI), or one exists
 * already (connected elsewhere while Connect was open). */
export const STALE = { DISCONNECTED: "disconnected", CONNECTED: "connected" } as const;
export type Stale = (typeof STALE)[keyof typeof STALE];

/** What the page says once it has read the connection again. */
export const STALE_SAID: Record<Stale, string> = {
  [STALE.DISCONNECTED]: "OpenBower was disconnected",
  [STALE.CONNECTED]: "OpenBower is already connected",
};

/** The setting a refusal names when the account already has its one
 * connection of the kind. */
const KIND_FIELD = "kind";

/** Whether a failed save or check means the page is out of date, and how;
 * null for a refusal the form shows itself. */
export function staleOf(failure: Extract<ApiResult<unknown>, { status: typeof RESULT.ERROR }>): Stale | null {
  if (isGone(failure)) return STALE.DISCONNECTED;
  return KIND_FIELD in fieldErrors(failure.body) ? STALE.CONNECTED : null;
}
