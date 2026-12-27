"use client";

import { FormField, Input, Select, fieldMessageId } from "@magpie/ui";

import { AGO_UNIT_LABEL, type IntervalUnit } from "@/app/_lib/interval";
import { AGO_UNITS } from "@/app/_lib/time-ago";

/** "How long ago": an amount and a unit ago, minutes or hours unless `units`
 * says otherwise (`_lib/time-ago`). Controlled; `problem` shows under it,
 * read with the amount. */
export function TimeAgoField<U extends IntervalUnit>({
  id,
  value,
  onChange,
  problem,
  units = AGO_UNITS as readonly IntervalUnit[] as readonly U[],
  autoFocus = false,
}: {
  id: string;
  value: { amount: string; unit: U };
  onChange: (value: { amount: string; unit: U }) => void;
  problem: string;
  units?: readonly U[];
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
          options={units.map((unit) => ({ value: unit, label: AGO_UNIT_LABEL[unit] }))}
        />
      </div>
    </FormField>
  );
}
