"use client";

import { WatchActionKindSchema } from "@magpie/schema";
import { AdvancedSettings, FormField, Input } from "@magpie/ui";

import { LOG_FIELD, LOG_FORM, LOG_ROWS, type LogValues } from "../../_lib/step-forms";
import { CadenceFields } from "./cadence-fields";
import { InputRowsField } from "./input-rows-field";
import type { FieldsProps } from "./view";

/** A log step's fields: what it logs (`InputRowsField`), when
 * (`CadenceFields`), and its prefix under Advanced. */
export function LogFields({ values, onChange, errors, idPrefix, autoFocus, watchId, place }: FieldsProps<LogValues>) {
  const id = (field: string) => `${idPrefix}-${field}`;
  return (
    <div className="space-y-6">
      <InputRowsField
        spec={LOG_ROWS}
        hint="Each row is a name in the log line and where its value comes from. With no rows, the whole post is logged."
        rows={values.rows}
        setRows={(rows) => onChange({ ...values, rows })}
        errors={errors}
        idPrefix={idPrefix}
        autoFocus={autoFocus}
        watchId={watchId}
        place={place}
        kind={WatchActionKindSchema.enum.log}
      />
      <CadenceFields
        values={values}
        onChange={(cadence) => onChange({ ...values, ...cadence })}
        errors={errors}
        idPrefix={idPrefix}
      />
      <AdvancedSettings changed={LOG_FORM.changed(values)} open={Boolean(errors[LOG_FIELD.PREFIX])}>
        <FormField
          label="Prefix"
          htmlFor={id(LOG_FIELD.PREFIX)}
          hint="Starts every line this step writes."
          error={errors[LOG_FIELD.PREFIX]}
        >
          <Input
            id={id(LOG_FIELD.PREFIX)}
            value={values.prefix}
            invalid={Boolean(errors[LOG_FIELD.PREFIX])}
            onChange={(event) => onChange({ ...values, prefix: event.target.value })}
          />
        </FormField>
      </AdvancedSettings>
    </div>
  );
}
