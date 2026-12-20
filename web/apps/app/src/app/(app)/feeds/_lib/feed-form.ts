// A feed's own settings (name, poll interval, retention) as the feed drawer
// edits them: the values while typing, the checks before sending, the write
// body, and where a refused write's errors land. The fields themselves are
// _components/feed-fields.tsx.

import type { FeedWrite } from "@magpie/api-utils";

import { REQUIRED } from "@/app/_lib/form-copy";

import { pollIntervalOf, pollIntervalProblem, secondsOf, type PollInterval } from "./poll-interval";

export const DEFAULT_POLL_SECONDS = 300;
export const DEFAULT_RETENTION_DAYS = 30;

/** What the fields hold while someone types: amounts stay text until they
 * are sent (an emptied number field must not read as 0). */
export type FeedFieldValues = { name: string; poll: PollInterval; retentionDays: string };

export const EMPTY_FEED_FIELDS: FeedFieldValues = {
  name: "",
  poll: pollIntervalOf(DEFAULT_POLL_SECONDS),
  retentionDays: String(DEFAULT_RETENTION_DAYS),
};

/** The server's field names for these fields, so a refused write's errors
 * (`fieldErrors`) land under the right one. */
export const FEED_FIELD = {
  NAME: "name",
  POLL: "poll_interval_seconds",
  RETENTION: "data.retention_days",
} as const;

const ON_A_FIELD = new Set<string>(Object.values(FEED_FIELD));
// A refusal of the feed's config as a whole (`{data: ["..."]}`, a policy
// check); retention is the only config field the form shows.
const CONFIG = "data";
export const RETENTION_MIN = 1;
export const RETENTION_MAX = 365;

/** The checks the form makes before sending (the server makes them too). */
export function checkFeedFields(values: FeedFieldValues): Record<string, string> {
  const errors: Record<string, string> = {};
  if (!values.name.trim()) errors[FEED_FIELD.NAME] = REQUIRED;
  const poll = pollIntervalProblem(values.poll);
  if (poll) errors[FEED_FIELD.POLL] = poll;
  const days = Number(values.retentionDays);
  if (!Number.isInteger(days) || days < RETENTION_MIN || days > RETENTION_MAX) {
    errors[FEED_FIELD.RETENTION] = `Keep items for ${RETENTION_MIN} to ${RETENTION_MAX} days.`;
  }
  return errors;
}

/** The fields an edit from `before` to `after` changed, by the server's
 * names, so their messages clear (they were about the old value). */
export function editedFeedFields(before: FeedFieldValues, after: FeedFieldValues): string[] {
  const edited: string[] = [];
  if (before.name !== after.name) edited.push(FEED_FIELD.NAME);
  if (before.poll.amount !== after.poll.amount || before.poll.unit !== after.poll.unit) edited.push(FEED_FIELD.POLL);
  if (before.retentionDays !== after.retentionDays) edited.push(FEED_FIELD.RETENTION);
  return edited;
}

/** A refused write's field errors, with a config-wide one moved under the
 * retention field. */
export function feedFieldErrors(fields: Record<string, string>): Record<string, string> {
  const { [CONFIG]: config, ...rest } = fields;
  return config && !rest[FEED_FIELD.RETENTION] ? { ...rest, [FEED_FIELD.RETENTION]: config } : rest;
}

/** What a refused write says above its buttons: nothing when every error sits
 * under one of the fields, else the first one that doesn't (a source the
 * server refused, a conflict), else the refusal's own message. */
export function formLevelError(fields: Record<string, string>, message: string): string {
  const elsewhere = Object.entries(fields).find(([key]) => !ON_A_FIELD.has(key));
  if (elsewhere) return elsewhere[1];
  return Object.keys(fields).length ? "" : message;
}

/** The write body for these values (without sources or `is_active`);
 * call after `checkFeedFields` passes. */
export function feedWriteOf(values: FeedFieldValues): Omit<FeedWrite, "is_active" | "sources"> {
  return {
    name: values.name.trim(),
    poll_interval_seconds: secondsOf(values.poll) ?? DEFAULT_POLL_SECONDS,
    data: { retention_days: Number(values.retentionDays) },
  };
}
