"use client";

import { FormField, Input, Select, fieldMessageId } from "@magpie/ui";

import { AGO_UNIT_OPTIONS, type AgoAmount } from "@/app/_lib/time-ago";

/** "How long ago": an amount and minutes or hours ago (`_lib/time-ago`).
 * Controlled; `problem` shows under it, read with the amount. */
export function TimeAgoField({
  id,
  value,
  onChange,
  problem,
  autoFocus = false,
}: {
  id: string;
  value: AgoAmount;
  onChange: (value: AgoAmount) => void;
  problem: string;
  /** The dialog's first field (Headless UI's `data-autofocus`). */
  autoFocus?: boolean;
}) {
  return (
    <FormField label="How long ago" htmlFor={id} error={problem}>
      <div className="flex gap-2">
        <Input
          id={id}
          type="number"
          inputMode="decimal"
          min={0}
          step="any"
          data-autofocus={autoFocus || undefined}
          value={value.amount}
          invalid={Boolean(problem)}
          aria-describedby={problem ? fieldMessageId(id) : undefined}
          className="min-w-0 flex-1"
          onChange={(event) => onChange({ ...value, amount: event.target.value })}
        />
        <Select
          label="Unit"
          className="w-36"
          value={value.unit}
          onChange={(unit) => onChange({ ...value, unit })}
          options={AGO_UNIT_OPTIONS}
        />
      </div>
    </FormField>
  );
}
