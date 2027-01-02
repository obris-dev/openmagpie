"use client";

import { WatchActionKindSchema } from "@magpie/schema";
import { FormField, Textarea } from "@magpie/ui";

import { SLACK_FIELD, SLACK_MESSAGE_MAX, SLACK_ROWS, type SlackValues } from "../../_lib/step-forms";
import { CadenceFields } from "./cadence-fields";
import { InputRowsField } from "./input-rows-field";
import { SlackConnectionField } from "./slack-connection-field";
import { SlackRecipientField } from "./slack-recipient-field";
import type { FieldsProps } from "./view";

/** A Slack step's fields: the connection it posts through
 * (`SlackConnectionField`), who to in its workspace (`SlackRecipientField`;
 * a new connection clears it, as a recipient is one workspace's), a message
 * above the cards, each card's lines (`InputRowsField`, labelled as typed)
 * and when it posts (`CadenceFields`). */
/** The Post to field's key while no connection is picked. */
const NO_CONNECTION = "";

export function SlackFields({ values, onChange, errors, idPrefix, autoFocus, watchId, place }: FieldsProps<SlackValues>) {
  const id = (part: string) => `${idPrefix}-${part}`;
  return (
    <div className="flex flex-col gap-6">
      <SlackConnectionField
        id={id(SLACK_FIELD.CONNECTION_ID)}
        value={values.connectionId}
        onChange={(connectionId) =>
          onChange({
            ...values,
            connectionId,
            recipient: connectionId === values.connectionId ? values.recipient : null,
          })
        }
        error={errors[SLACK_FIELD.CONNECTION_ID]}
        autoFocus={autoFocus}
      />
      <SlackRecipientField
        // A new connection is a new workspace: its lists, and an id being typed, start over.
        key={values.connectionId ?? NO_CONNECTION}
        id={id(SLACK_FIELD.RECIPIENT)}
        connectionId={values.connectionId}
        value={values.recipient}
        onChange={(recipient) => onChange({ ...values, recipient })}
        error={errors[SLACK_FIELD.RECIPIENT]}
      />
      <FormField
        label="Message"
        htmlFor={id(SLACK_FIELD.MESSAGE)}
        optional
        hint="A line above the cards."
        error={errors[SLACK_FIELD.MESSAGE]}
      >
        <Textarea
          id={id(SLACK_FIELD.MESSAGE)}
          rows={2}
          maxLength={SLACK_MESSAGE_MAX}
          value={values.message}
          invalid={Boolean(errors[SLACK_FIELD.MESSAGE])}
          onChange={(event) => onChange({ ...values, message: event.target.value })}
        />
      </FormField>
      <InputRowsField
        spec={SLACK_ROWS}
        hint="Each row is a line on the card: where its value comes from and its label. The linked title is on every card."
        rows={values.rows}
        setRows={(rows) => onChange({ ...values, rows })}
        errors={errors}
        idPrefix={idPrefix}
        autoFocus={false}
        watchId={watchId}
        place={place}
        kind={WatchActionKindSchema.enum.slack}
      />
      <CadenceFields
        values={values}
        onChange={(cadence) => onChange({ ...values, ...cadence })}
        errors={errors}
        idPrefix={idPrefix}
      />
    </div>
  );
}
