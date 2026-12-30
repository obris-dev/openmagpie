import { ConnectionKindSchema, SlackSettingsSchema, type ConnectionWire } from "@magpie/schema";
import type { ConnectionWrite } from "@magpie/api-utils";

import { settingText } from "@/app/_lib/connection-form";
import { newCheck, splitRefusalBy, type FormCheck } from "@/app/_lib/form-check";
import { MASKED } from "@/app/_lib/masked";
import { shownHost } from "@/app/_lib/webhook-target";

/** This page's kind of connection, as the contract names it. */
export const SLACK_KIND = ConnectionKindSchema.enum.slack;

/** A Slack connection's fields, by the names the server files a refusal
 * under (a 400's keys, a check's `field`). */
export const SLACK_FIELD = {
  NAME: "name",
  TOKEN: "bot_token",
  API: "api_url",
} as const;

/** Slack's own API, the one a connection reaches unless it's GovSlack's. */
export const SLACK_API_URL = SlackSettingsSchema.shape.api_url.parse(undefined);

export type SlackFormValues = { name: string; token: string; apiUrl: string };

export function emptySlackForm(): SlackFormValues {
  return { name: "", token: "", apiUrl: SLACK_API_URL };
}

/** A saved connection's form: its token comes back masked and is sent back
 * so to keep it; its API address as saved, so an edit never resets a
 * GovSlack one to Slack's. */
export function slackFormOf(connection: ConnectionWire): SlackFormValues {
  const settings = connection.settings ?? {};
  return {
    name: connection.name,
    token: settingText(settings, SLACK_FIELD.TOKEN),
    apiUrl: settingText(settings, SLACK_FIELD.API) || SLACK_API_URL,
  };
}

/** Whether the connection has a token saved (sent back masked). */
export function hasSavedToken(connection: ConnectionWire | null): boolean {
  return settingText(connection?.settings ?? {}, SLACK_FIELD.TOKEN) === MASKED;
}

/** The settings a save or a check sends: the token as typed, or masked to
 * keep the saved one, and the API address. */
export function slackSettingsOf(values: SlackFormValues) {
  return { [SLACK_FIELD.TOKEN]: values.token.trim(), [SLACK_FIELD.API]: values.apiUrl.trim() };
}

/** A save: an empty name leaves it to the server (a new one is named for
 * its workspace; an edit keeps its own). */
export function slackWriteOf(values: SlackFormValues): ConnectionWrite {
  return { kind: SLACK_KIND, name: values.name.trim() || null, settings: slackSettingsOf(values) };
}

/** What Save and Check connection need first: a token and an API address;
 * an edit, its name (cleared, it would keep the old one). */
export function checkSlackForm(values: SlackFormValues, { editing = false }: { editing?: boolean } = {}): FormCheck {
  const check = newCheck();
  if (editing && !values.name.trim()) check.required.push(SLACK_FIELD.NAME);
  if (!values.token.trim()) check.required.push(SLACK_FIELD.TOKEN);
  if (!values.apiUrl.trim()) check.required.push(SLACK_FIELD.API);
  return check;
}

const FIELD_OF: Record<keyof SlackFormValues, string> = {
  name: SLACK_FIELD.NAME,
  token: SLACK_FIELD.TOKEN,
  apiUrl: SLACK_FIELD.API,
};

/** The fields an edit changed, so their messages clear (`withoutEdited`). */
export function editedSlackFields(before: SlackFormValues, after: SlackFormValues): string[] {
  return (Object.keys(FIELD_OF) as (keyof SlackFormValues)[])
    .filter((key) => before[key] !== after[key])
    .map((key) => FIELD_OF[key]);
}

/** Every field the drawer shows (API address under Advanced). */
export const SLACK_SHOWN_FIELDS: readonly string[] = Object.values(SLACK_FIELD);

/** A refusal split for the drawer: each field's message under its box,
 * anything else (changed meanwhile, a throttle) in the footer. */
export function splitSlackRefusal(fields: Record<string, string>, message: string) {
  return splitRefusalBy(fields, message, (key) => SLACK_SHOWN_FIELDS.includes(key));
}

/** What Advanced says was changed: the API address's host when it isn't
 * Slack's own (a trailing slash is the same address); none otherwise. */
export function apiChange(values: SlackFormValues): string[] {
  const typed = values.apiUrl.trim().replace(/\/+$/, "");
  return typed === SLACK_API_URL ? [] : [`API ${shownHost(typed)}`];
}
