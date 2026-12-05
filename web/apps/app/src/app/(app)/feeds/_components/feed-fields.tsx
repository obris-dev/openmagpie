"use client";

import type { FeedWrite } from "@magpie/api-utils";
import { FormField, Input, Select } from "@magpie/ui";

import { formatInterval } from "../_lib/format";

// How often a feed can poll, as a short pick list (the server's floor is a
// minute; a feed set to something else keeps it as its own option).
const POLL_INTERVALS = [300, 900, 1800, 3600, 21_600, 86_400];
export const DEFAULT_POLL_SECONDS = 300;
export const DEFAULT_RETENTION_DAYS = 30;

/** What the fields hold while someone types: retention stays text until it is
 * sent (an emptied number field must not read as 0). */
export type FeedFieldValues = { name: string; pollIntervalSeconds: number; retentionDays: string };

export const EMPTY_FEED_FIELDS: FeedFieldValues = {
  name: "",
  pollIntervalSeconds: DEFAULT_POLL_SECONDS,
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
const RETENTION_MIN = 1;
const RETENTION_MAX = 365;

/** The checks the form makes before sending (the server makes them too). */
export function checkFeedFields(values: FeedFieldValues): Record<string, string> {
  const errors: Record<string, string> = {};
  if (!values.name.trim()) errors[FEED_FIELD.NAME] = "Give the feed a name.";
  const days = Number(values.retentionDays);
  if (!Number.isInteger(days) || days < RETENTION_MIN || days > RETENTION_MAX) {
    errors[FEED_FIELD.RETENTION] = `Keep items for ${RETENTION_MIN} to ${RETENTION_MAX} days.`;
  }
  return errors;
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

/** The write body for these values (without sources or `is_active`). */
export function feedWriteOf(values: FeedFieldValues): Omit<FeedWrite, "is_active" | "sources"> {
  return {
    name: values.name.trim(),
    poll_interval_seconds: values.pollIntervalSeconds,
    data: { retention_days: Number(values.retentionDays) },
  };
}

/** A feed's own settings: its name, how often it polls, how long it keeps
 * items. Controlled; errors are keyed by `FEED_FIELD`. */
export function FeedFields({
  values,
  errors,
  onChange,
  idPrefix = "feed",
}: {
  values: FeedFieldValues;
  errors: Record<string, string>;
  onChange: (values: FeedFieldValues) => void;
  idPrefix?: string;
}) {
  const intervals = POLL_INTERVALS.includes(values.pollIntervalSeconds)
    ? POLL_INTERVALS
    : [...POLL_INTERVALS, values.pollIntervalSeconds].sort((a, b) => a - b);
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <FormField label="Name" htmlFor={`${idPrefix}-name`} error={errors[FEED_FIELD.NAME]} className="sm:col-span-2">
        <Input
          id={`${idPrefix}-name`}
          value={values.name}
          invalid={Boolean(errors[FEED_FIELD.NAME])}
          onChange={(event) => onChange({ ...values, name: event.target.value })}
          placeholder="Self-hosting chatter"
          maxLength={255}
          required
        />
      </FormField>
      <FormField label="Polls every" htmlFor={`${idPrefix}-poll`} error={errors[FEED_FIELD.POLL]}>
        <Select
          id={`${idPrefix}-poll`}
          value={values.pollIntervalSeconds}
          invalid={Boolean(errors[FEED_FIELD.POLL])}
          onChange={(event) => onChange({ ...values, pollIntervalSeconds: Number(event.target.value) })}
        >
          {intervals.map((seconds) => (
            <option key={seconds} value={seconds}>
              {formatInterval(seconds)}
            </option>
          ))}
        </Select>
      </FormField>
      <FormField
        label="Keeps items for (days)"
        htmlFor={`${idPrefix}-retention`}
        hint="1 to 365 days."
        error={errors[FEED_FIELD.RETENTION]}
      >
        <Input
          id={`${idPrefix}-retention`}
          type="number"
          inputMode="numeric"
          min={1}
          max={365}
          value={values.retentionDays}
          invalid={Boolean(errors[FEED_FIELD.RETENTION])}
          onChange={(event) => onChange({ ...values, retentionDays: event.target.value })}
        />
      </FormField>
    </div>
  );
}
