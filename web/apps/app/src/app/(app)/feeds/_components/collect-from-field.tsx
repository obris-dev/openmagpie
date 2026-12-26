"use client";

import { FormField, Input, Select } from "@magpie/ui";

import { AGO_UNIT_LABEL } from "@/app/_lib/interval";
import { localInput } from "@/app/_lib/local-time";
import {
  COLLECT_FROM,
  earliestFrom,
  fromOptions,
  type FromChoice,
} from "../_lib/collect-from";
import { INTERVAL_UNIT } from "@/app/_lib/interval";

/** Where a resync moves sources to (`_lib/collect-from`): the option, and a
 * time ago or a date-time when it's one of those. Controlled; `problems` are
 * `fromProblems`' answers. */
export function CollectFromField({
  label,
  choice,
  onChange,
  retentionDays,
  openedAt,
  problems,
  idPrefix,
}: {
  label: string;
  choice: FromChoice;
  onChange: (choice: FromChoice) => void;
  retentionDays: number;
  /** When the form opened: the bounds a chosen time is checked against. */
  openedAt: number;
  problems: { ago: string; at: string };
  idPrefix: string;
}) {
  return (
    <div className="space-y-4">
      <FormField label={label} htmlFor={`${idPrefix}-to`}>
        <Select
          id={`${idPrefix}-to`}
          label={label}
          value={choice.to}
          onChange={(to) => onChange({ ...choice, to })}
          options={fromOptions(retentionDays)}
        />
      </FormField>
      {choice.to === COLLECT_FROM.AGO && (
        <FormField label="How long ago" htmlFor={`${idPrefix}-ago`} error={problems.ago}>
          <div className="flex gap-2">
            <Input
              id={`${idPrefix}-ago`}
              type="number"
              inputMode="decimal"
              min={0}
              step="any"
              value={choice.ago.amount}
              invalid={Boolean(problems.ago)}
              className="min-w-0 flex-1"
              onChange={(event) => onChange({ ...choice, ago: { ...choice.ago, amount: event.target.value } })}
            />
            <Select
              label="Unit"
              className="w-36"
              value={choice.ago.unit}
              onChange={(unit) => onChange({ ...choice, ago: { ...choice.ago, unit } })}
              options={Object.values(INTERVAL_UNIT).map((unit) => ({ value: unit, label: AGO_UNIT_LABEL[unit] }))}
            />
          </div>
        </FormField>
      )}
      {choice.to === COLLECT_FROM.AT && (
        <FormField label="From" htmlFor={`${idPrefix}-at`} error={problems.at}>
          <Input
            id={`${idPrefix}-at`}
            type="datetime-local"
            value={choice.at}
            min={localInput(earliestFrom(openedAt, retentionDays))}
            max={localInput(new Date(openedAt))}
            invalid={Boolean(problems.at)}
            onChange={(event) => onChange({ ...choice, at: event.target.value })}
          />
        </FormField>
      )}
    </div>
  );
}
