"use client";

import { FormField, Input, Select } from "@magpie/ui";

import { INTERVAL_UNIT } from "@/app/_lib/interval";
import { localInput } from "@/app/_lib/local-time";
import {
  COLLECT_FROM,
  earliestFrom,
  fromOptions,
  type FromChoice,
} from "../_lib/collect-from";
import { TimeAgoField } from "../../_components/time-ago-field";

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
        <TimeAgoField
          id={`${idPrefix}-ago`}
          value={choice.ago}
          onChange={(ago) => onChange({ ...choice, ago })}
          problem={problems.ago}
          units={Object.values(INTERVAL_UNIT)}
        />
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
