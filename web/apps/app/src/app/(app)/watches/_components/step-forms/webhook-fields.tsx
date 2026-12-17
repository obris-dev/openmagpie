"use client";

import { WatchActionKindSchema } from "@magpie/schema";
import { AdvancedSettings } from "@magpie/ui";

import { TargetAdvancedFields, TargetFields } from "@/app/(app)/_components/webhook-target/target-fields";
import { targetAdvancedError } from "@/app/_lib/webhook-target";

import { WEBHOOK_FIELD, WEBHOOK_FORM, WEBHOOK_LIST_HEADING, sendsToSaved, type WebhookValues } from "../../_lib/step-forms";
import { CadenceFields } from "./cadence-fields";
import { InputMapField } from "./input-map-field";
import { SendToField } from "./send-to-field";
import type { FieldsProps } from "./view";

/** A webhook step's fields: where it sends (`SendToField`: a saved webhook,
 * or this step's own URL and Authentication, with the method and other
 * headers under Advanced), what (`InputMapField`) and when
 * (`CadenceFields`). */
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
  const own = !sendsToSaved(values);
  return (
    // A flex column, not space-y: a gap skips a hidden part (the step's own
    // URL fields and Advanced while it sends to a saved webhook), a margin
    // doesn't.
    <div className="flex flex-col gap-6">
      <SendToField
        id={`${idPrefix}-${WEBHOOK_FIELD.WEBHOOK_ID}`}
        value={values.sendTo}
        onChange={(sendTo) => onChange({ ...values, sendTo })}
        error={errors[WEBHOOK_FIELD.WEBHOOK_ID]}
        autoFocus={autoFocus}
      />
      {/* Hidden, not unmounted, while it sends to a saved webhook: a switch
          back finds the step's own URL as it was (a saved one still offers
          to be kept). Only the variant picked is saved (`toConfig`). */}
      <div hidden={!own} className="space-y-6">
        <TargetFields
          values={values}
          onChange={(target) => onChange({ ...values, ...target })}
          errors={errors}
          idPrefix={idPrefix}
          autoFocus={false}
        />
      </div>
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
      <div hidden={!own}>
        <AdvancedSettings changed={WEBHOOK_FORM.changed(values)} open={advancedError}>
          <TargetAdvancedFields
            values={values}
            onChange={(target) => onChange({ ...values, ...target })}
            errors={errors}
            idPrefix={idPrefix}
          />
        </AdvancedSettings>
      </div>
    </div>
  );
}
