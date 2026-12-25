"use client";

import { FormField, Input, Select, fieldMessageId } from "@magpie/ui";

import { FIRST_POLL, FIRST_POLL_LABEL, FIRST_POLL_UNIT_OPTIONS, type FirstPollChoice } from "../_lib/first-poll";

/** Where a new source's first poll starts (`_lib/first-poll`): now, or how
 * long ago. Controlled; `problem` is `firstPollProblem`'s answer. On a paused
 * feed it's off, saying what brings it back (a resume starts every source
 * from now). */
export function FirstPollField({
  label,
  choice,
  onChange,
  problem,
  paused,
  idPrefix,
}: {
  label: string;
  choice: FirstPollChoice;
  onChange: (choice: FirstPollChoice) => void;
  problem: string;
  paused: boolean;
  idPrefix: string;
}) {
  return (
    <div className="space-y-4 sm:max-w-sm">
      <FormField
        label={label}
        htmlFor={`${idPrefix}-from`}
        hint={paused ? "Resume the feed to change the first poll." : undefined}
      >
        <Select
          id={`${idPrefix}-from`}
          label={label}
          value={paused ? FIRST_POLL.NOW : choice.from}
          disabled={paused}
          describedBy={paused ? fieldMessageId(`${idPrefix}-from`) : undefined}
          onChange={(from) => onChange({ ...choice, from })}
          options={Object.values(FIRST_POLL).map((value) => ({ value, label: FIRST_POLL_LABEL[value] }))}
        />
      </FormField>
      {!paused && choice.from === FIRST_POLL.EARLIER && (
        <FormField label="How long ago" htmlFor={`${idPrefix}-ago`} error={problem}>
          <div className="flex gap-2">
            <Input
              id={`${idPrefix}-ago`}
              type="number"
              inputMode="decimal"
              min={0}
              step="any"
              value={choice.ago.amount}
              invalid={Boolean(problem)}
              className="min-w-0 flex-1"
              onChange={(event) => onChange({ ...choice, ago: { ...choice.ago, amount: event.target.value } })}
            />
            <Select
              label="Unit"
              className="w-36"
              value={choice.ago.unit}
              onChange={(unit) => onChange({ ...choice, ago: { ...choice.ago, unit } })}
              options={FIRST_POLL_UNIT_OPTIONS}
            />
          </div>
        </FormField>
      )}
    </div>
  );
}
