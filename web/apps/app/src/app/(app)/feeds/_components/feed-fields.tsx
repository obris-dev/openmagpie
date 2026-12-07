"use client";

import { FormField, Input, Select } from "@magpie/ui";

import { FEED_FIELD, RETENTION_MAX, RETENTION_MIN, type FeedFieldValues } from "../_lib/feed-form";
import { POLL_UNIT, type PollUnit } from "../_lib/poll-interval";

const POLL_UNIT_LABEL: Record<PollUnit, string> = {
  [POLL_UNIT.MINUTES]: "minutes",
  [POLL_UNIT.HOURS]: "hours",
  [POLL_UNIT.DAYS]: "days",
};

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
        <div className="flex gap-2">
          <Input
            id={`${idPrefix}-poll`}
            type="number"
            inputMode="decimal"
            min={0}
            step="any"
            className="min-w-0 flex-1"
            value={values.poll.amount}
            invalid={Boolean(errors[FEED_FIELD.POLL])}
            onChange={(event) => onChange({ ...values, poll: { ...values.poll, amount: event.target.value } })}
          />
          <Select
            label="Unit"
            className="w-32"
            value={values.poll.unit}
            onChange={(unit) => onChange({ ...values, poll: { ...values.poll, unit } })}
            options={Object.values(POLL_UNIT).map((unit) => ({ value: unit, label: POLL_UNIT_LABEL[unit] }))}
          />
        </div>
      </FormField>
      <FormField
        label="Keeps items for (days)"
        htmlFor={`${idPrefix}-retention`}
        hint={`${RETENTION_MIN} to ${RETENTION_MAX} days.`}
        error={errors[FEED_FIELD.RETENTION]}
      >
        <Input
          id={`${idPrefix}-retention`}
          type="number"
          inputMode="numeric"
          min={RETENTION_MIN}
          max={RETENTION_MAX}
          value={values.retentionDays}
          invalid={Boolean(errors[FEED_FIELD.RETENTION])}
          onChange={(event) => onChange({ ...values, retentionDays: event.target.value })}
        />
      </FormField>
    </div>
  );
}
