"use client";

import { WatchActionKindSchema } from "@magpie/schema";
import { AdvancedSettings } from "@magpie/ui";

import { WEBHOOK_FIELD, WEBHOOK_FORM, WEBHOOK_LIST_HEADING, targetAdvancedError, type WebhookValues } from "../../_lib/step-forms";
import { CadenceFields } from "./cadence-fields";
import { InputMapField } from "./input-map-field";
import { TargetAdvancedFields, TargetFields } from "./webhook-target-fields";
import type { FieldsProps } from "./view";

/** A webhook step's fields: where it sends (URL, Secret), what
 * (`InputMapField`), when (`CadenceFields`), and the method and other
 * headers under Advanced. */
export function WebhookFields({
  values,
  onChange,
  errors,
  idPrefix,
  autoFocus,
  watchId,
  place,
}: FieldsProps<WebhookValues>) {
  const advancedError = targetAdvancedError(errors);
  return (
    <div className="space-y-6">
      <TargetFields
        values={values}
        onChange={(target) => onChange({ ...values, ...target })}
        errors={errors}
        idPrefix={idPrefix}
        autoFocus={autoFocus}
      />
      <InputMapField
        field={WEBHOOK_FIELD.FIELDS}
        heading={WEBHOOK_LIST_HEADING}
        hint="Each row is a name in what's sent and where its value comes from. With no rows, the whole post is sent."
        rows={values.rows}
        setRows={(rows) => onChange({ ...values, rows })}
        errors={errors}
        idPrefix={idPrefix}
        autoFocus={false}
        watchId={watchId}
        place={place}
        kind={WatchActionKindSchema.enum.webhook}
      />
      <CadenceFields
        values={values}
        onChange={(cadence) => onChange({ ...values, ...cadence })}
        errors={errors}
        idPrefix={idPrefix}
      />
      <AdvancedSettings changed={WEBHOOK_FORM.changed(values)} open={advancedError}>
        <TargetAdvancedFields
          values={values}
          onChange={(target) => onChange({ ...values, ...target })}
          errors={errors}
          idPrefix={idPrefix}
        />
      </AdvancedSettings>
    </div>
  );
}
