"use client";

import { DeliveryCadenceSchema, type DeliveryCadence } from "@magpie/schema";
import { FormField, Input, Select } from "@magpie/ui";

import { INTERVAL_UNIT, type IntervalUnit } from "@/app/_lib/interval";
import { DELIVERY_FIELD, type DeliveryValues } from "../../_lib/step-forms";
import { CADENCE_LABEL } from "../../_lib/steps";

const DELIVERY_OPTIONS: { value: DeliveryCadence; label: string }[] = DeliveryCadenceSchema.options.map((value) => ({
  value,
  label: CADENCE_LABEL[value],
}));

const UNIT_OPTIONS: { value: IntervalUnit; label: string }[] = [
  { value: INTERVAL_UNIT.MINUTES, label: "minutes" },
  { value: INTERVAL_UNIT.HOURS, label: "hours" },
  { value: INTERVAL_UNIT.DAYS, label: "days" },
];

type Cadence = Pick<DeliveryValues, "delivery" | "every">;

/** When a delivery step sends: as each item comes, or in batches every
 * [amount] [unit]. */
export function CadenceFields({
  values,
  onChange,
  errors,
  idPrefix,
}: {
  values: Cadence;
  onChange: (values: Cadence) => void;
  errors: Partial<Record<string, string>>;
  idPrefix: string;
}) {
  const id = (field: string) => `${idPrefix}-${field}`;
  return (
    <>
    <FormField label="Delivery" htmlFor={id(DELIVERY_FIELD.DELIVERY)} error={errors[DELIVERY_FIELD.DELIVERY]}>
      <Select
        id={id(DELIVERY_FIELD.DELIVERY)}
        label="Delivery"
        value={values.delivery}
        onChange={(delivery) => onChange({ ...values, delivery })}
        options={DELIVERY_OPTIONS}
      />
    </FormField>
    {values.delivery === DeliveryCadenceSchema.enum.digest && (
      <FormField label="Every" htmlFor={id(DELIVERY_FIELD.EVERY)} error={errors[DELIVERY_FIELD.EVERY]}>
        <div className="flex gap-2">
          <Input
            id={id(DELIVERY_FIELD.EVERY)}
            inputMode="decimal"
            className="w-24"
            value={values.every.amount}
            invalid={Boolean(errors[DELIVERY_FIELD.EVERY])}
            onChange={(event) => onChange({ ...values, every: { ...values.every, amount: event.target.value } })}
          />
          <div className="w-36">
            <Select
              label="Unit"
              value={values.every.unit}
              onChange={(unit) => onChange({ ...values, every: { ...values.every, unit } })}
              options={UNIT_OPTIONS}
            />
          </div>
        </div>
      </FormField>
    )}
    </>
  );
}
