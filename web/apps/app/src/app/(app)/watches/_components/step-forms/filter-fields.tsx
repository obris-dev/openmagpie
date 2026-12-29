"use client";

import { AdvancedSettings, FormField, Input, Textarea } from "@magpie/ui";

import { FILTER_FIELD, FILTER_FORM, type FilterValues } from "../../_lib/step-forms";
import { ModelField } from "./model-field";
import { ReadLinkedField } from "./read-linked-field";
import type { FieldsProps } from "./view";

/** A filter's fields: what it looks for, the score a post passes at and the
 * model; whether it reads linked pages, on by default, under Advanced. */
export function FilterFields({ values, onChange, errors, idPrefix, autoFocus }: FieldsProps<FilterValues>) {
  const id = (field: string) => `${idPrefix}-${field}`;
  return (
    <div className="space-y-6">
      <FormField label="Looks for" htmlFor={id(FILTER_FIELD.INSTRUCTIONS)} error={errors[FILTER_FIELD.INSTRUCTIONS]}>
        <Textarea
          id={id(FILTER_FIELD.INSTRUCTIONS)}
          rows={4}
          // The drawer's Dialog focuses this as it opens (Headless UI).
          data-autofocus={autoFocus || undefined}
          value={values.instructions}
          invalid={Boolean(errors[FILTER_FIELD.INSTRUCTIONS])}
          onChange={(event) => onChange({ ...values, instructions: event.target.value })}
        />
      </FormField>
      <FormField
        label="Passes at"
        htmlFor={id(FILTER_FIELD.THRESHOLD)}
        hint="Above 0, up to 1; higher lets fewer posts through"
        error={errors[FILTER_FIELD.THRESHOLD]}
      >
        <Input
          id={id(FILTER_FIELD.THRESHOLD)}
          type="number"
          inputMode="decimal"
          min={0}
          max={1}
          step={0.05}
          className="w-28"
          value={values.threshold}
          invalid={Boolean(errors[FILTER_FIELD.THRESHOLD])}
          onChange={(event) => onChange({ ...values, threshold: event.target.value })}
        />
      </FormField>
      <ModelField
        id={id(FILTER_FIELD.ENGINE)}
        choice={{ connectionId: values.connectionId, model: values.model }}
        error={errors[FILTER_FIELD.ENGINE]}
        onChange={(choice) => onChange({ ...values, ...choice })}
      />
      <AdvancedSettings
        changed={FILTER_FORM.changed(values)}
        open={Boolean(errors[FILTER_FIELD.READ_LINKED])}
      >
        <ReadLinkedField
          id={id(FILTER_FIELD.READ_LINKED)}
          checked={values.readLinked}
          hint="Score a post by the page it links to as well as its own text."
          onChange={(readLinked) => onChange({ ...values, readLinked })}
        />
      </AdvancedSettings>
    </div>
  );
}
